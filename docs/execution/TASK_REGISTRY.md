# Task Registry

## TASK-0466 相关能量与条件不确定度传播

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0466 | 显式误差来源与完整输入覆盖，传播状态/校正/基准储库能量及温度、电位、pH的一阶不确定度；共享误差先合并响应再求方差，未知不得当零；新版本标签贯通ML冻结/恢复/追加重放 | codex | completed | L2_capability_slice | readiness/TASK-0466.md；TEST-1068：VASP/ML包2132、核心工具/冻结/更新消费者211、最终3个新专项加源码工具133通过；v1-v4完整对象/行/摘要与b28b0aa独立生产源码一致；8文件Ruff/format/外部编译、方法YAML、仓库契约/diff通过。仅合成一阶声明传播，不认证协方差、来源、真实误差或覆盖率；固定均值条件近似有边界，不含真实计算或晋升 |

## TASK-0465 显式能量分项覆盖与校正一次计数

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0465 | 通用物理能量分项覆盖检查，阻止状态能量/状态校正/反应校正及自动储库项重复计入；显式新标签与ML冻结/恢复/追加同版本重放，保留旧合同 | codex | completed | L2_capability_slice | readiness/TASK-0465.md；TEST-1067：VASP/ML两包2104项、相关消费者390项通过，最后引用严格匹配修正由51项专项验收；当前源码stdio v2/v4两项通过，v1-v3完整标签/行及摘要独立基线一致；8文件静态/编译、方法YAML和仓库契约/diff通过。仅声明一致性和合成工程验证，不认证来源、识别隐藏/改名分项或解决误差传播，无真实计算/远端或晋升；历史证据缺失基线问题保留 |

## TASK-0464 通用反应守恒与基准储库能量记账

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0464 | 通用元素/电荷守恒与显式基准储库能量；新v3标签贯通收集、ML冻结/恢复/追加和版本重放，旧v1/v2不静默重解释 | codex | completed | L2_capability_slice | readiness/TASK-0464.md；TEST-1066：相关消费者374通过，VASP/ML两包2075通过；上一提交v2完整标签/行及两级摘要一致；9文件静态/编译、仓库契约/diff通过；公共包广域中断时749通过/4失败，2项旧夹具修正已在相关复跑通过，2项历史执行记录缺失基线失败保留，不声称全包全绿；仅合成工程验证，无真实计算/远端或晋升 |

## TASK-0463 通用电化学储库约定版本化与标签重放修复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0463 | 修复耗电子反应边的电位方向；显式建模目标/基准 SHE、RHE 标尺，避免 pH 双计；公共算术贯通新 v2 标签与 ML 冻结，历史 v1 仅显式重放且保留原摘要 | codex | completed | L2_capability_slice | readiness/TASK-0463.md；TEST-1065：最终储库/标签/历史/冻结与原探针 118 passed，源码工具 75 passed，VASP+ML 包 2036 passed；跨模块首轮406 passed/3旧夹具失败，补显式约定后原3项通过；静态/编译/仓库契约/diff通过；仅合成工程验证，历史须明确重放或重建，无真实项目计算/训练/远端或晋升 |

## TASK-0462 电化学标签目标值与推导输入一致性冻结校验

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0462 | 在 ML 数据集冻结边界重新播放版本化电化学 reaction label 算术，校验 `reaction_free_energy_ev` 与 `derivation_inputs` 一致，阻止仅重算 `label_sha256` 的目标替换进入训练数据；保持现有来源、参考态、结构/反应身份、分组、更新和历史兼容合同 | codex | completed | L2_capability_slice | readiness/TASK-0462.md；电化学冻结 38 passed，冻结/分组/标签更新恢复行为 116 passed，最近三个任务专项 36 passed；完整链原跑 443 passed/1 旧断言失败，更新到前置拒绝合同后两个目标替换入口测试 2 passed；Ruff/format/compile、仓库契约和 diff check；无训练/计算/runner/远端写入/晋升，提交后工作区清洁 |

## TASK-0461 候选预测模型与特征内容摘要贯通可恢复溯源

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0461 | 为带候选预测绑定的新溯源保存模型工件与特征配方内容摘要，并在模型恢复、队列入队、完成反馈和下一轮规划边界要求与嵌套绑定一致；保留无绑定历史结构兼容 | codex | completed | L2_capability_slice | readiness/TASK-0461.md；替换已导入候选 provenance 的模型引用/内容摘要并重算外层哈希的 RED/GREEN；候选恢复、排序、队列、收集反馈、标签更新、下一轮规划和状态计划恢复专项；最近三任务 36 passed、触及完整链 444 passed、状态计划 49 passed；Ruff/format/compile、仓库契约和 diff check；无真实训练/计算/runner/远端写入/晋升，提交后工作区清洁 |

## TASK-0460 候选预测绑定降级的反馈拒绝

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0460 | 为新导入候选的溯源记录保存显式绑定必需标记；下一轮反馈在候选绑定被省略、置空或降级时拒绝，同时保留无标记历史队列记录的身份回退 | codex | completed | L2_capability_slice | readiness/TASK-0460.md；合成已完成队列中移除 `candidate_prediction_binding`、保留来源并重算外层摘要的 RED/GREEN；候选提案、队列反馈、历史兼容与标签下一轮聚焦；最近三任务专项 36 passed，触及行为 54 passed，完整链条 438 passed；Ruff/format/外部 compile/仓库契约/diff check；外部临时 SQLite 与验证缓存；不训练/计算/runner/远端写入/晋升 |

## TASK-0459 候选预测评估回执与预测溯源一致性门禁

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0459 | 在候选预测溯源中显式保存评估回执摘要，并要求它与嵌套候选绑定一致；模型恢复、队列入队和完成反馈拒绝缺失或漂移，保留无候选绑定历史结构兼容 | codex | completed | L2_capability_slice | readiness/TASK-0459.md；替换评估回执并重算外层哈希的 RED/GREEN，候选/队列/反馈/下一轮专项 155 passed，训练/评估到标签下一轮链条 434 passed，最近三个任务 36 passed；Ruff/format/compile、仓库契约和 diff check 通过；无训练、计算、runner、远端写入或生产晋升，提交后工作区清洁 |

## TASK-0458 冻结数据集显式分组契约一致性

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0458 | 在 `DatasetSnapshot` 结构边界强制显式 `SplitStrategySpec.group_columns` 与快照分组字段一致，阻止恢复/绑定阶段携带不一致的分组声明；保留旧 `row_identity_columns` 回退快照兼容，不改变完整 CSV 重冻结与训练/评估主路径 | codex | completed | L2_capability_slice | readiness/TASK-0458.md；47 项结构/回退专项与 431 项训练/评估/候选/反馈链回归通过；Ruff、format、compile、仓库契约和 diff check 通过；TEST-1060；仅合成本地工程验证，不训练、不计算、不派发、不远端写入，提交后工作区清洁，整体 goal active |

## TASK-0457 原物化暂存别名的显式授权清理与恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0457 | 从原prepared验证准确暂存/最终双链接，显式冻结清理计划，以独立当前授权移除唯一原暂存别名并接原完整对账；不扫描/重发/删除最终文件 | codex | completed | L2_capability_slice | readiness/TASK-0457.md；ARCHITECTURE_MAP/03/01/02/04/08/12/14/15/16/17/23、core/ops规则、ADR-0007/0018及原core固定目录/ops归档和0454-0456证据。TEST-1059：缺入口RED、双链接计划/准确删除/原对账和历史仅读，独立action/profile/命令/预算/失效票、来源或目录/文件身份漂移/多链接/同字节新inode拒绝，unlink前后/未知回复/新进程恢复反例；core原发布读取及ops非真实服务包、静态/契约。单项删除权限公共边界，不混MCP发行适配或真实执行；无子agent/安装/同步，外部合成验证，本地清洁提交不推送，工程候选不晋升，整体goal active |

## TASK-0456 日常完整对账记录的受控持久保存与恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0456 | 从原prepared pin显式对账并在现local/materialize记录权限下持久保存完整composite，严格绑定新记录目录/原来源/首次观察/字节预算，返回原inspector及七文件链可读pin；不重发原文件或清理暂存 | codex | completed | L2_capability_slice | readiness/TASK-0456.md；ARCHITECTURE_MAP/03/02/04/08/14/15/16/17/23、core规则及ADR-0007/0018，0453-0455证据与原issuer/_local_authority/_Records/完整对账reader。缺工具RED、两日常模式保存/原v1读回、当前权限/命令/目录/预算反例、写前后撤权或来源漂移/回执丢失不重发，新进程历史过期禁写恢复，完整持久对账接原外部标签冻结/下一轮。TEST-1058：稳定源码主专项62及外部链2通过，48新增；四Python静态/编译及契约通过，14文件精确清洁提交收据外置。固定记录目录改名/替换/链接不重定向写；独立记录写权限公共合同，暂存删除边界另行；外部测试缓存证据、无子agent/安装/同步/真实执行，本地提交清洁不推送，工程候选不晋升，整体goal active |

## TASK-0455 日常物化锚点持久保存与显式对账接续

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0455 | 原日常物化在独占发布前持久保存准确prepared锚点，新增显式仅读对账工具；完整对账文档可由调用者保存并接原inspection/七文件能量及标签链，不自动重发/采用/清理 | codex | completed | L2_capability_slice | readiness/TASK-0455.md；ARCHITECTURE_MAP/03/02/04/08/14/15/16/17/23、core规则与ADR-0007/0018；复用0452-0454及6ea0704证据、原issuer/_Records/物化及七文件来源。缺工具RED；准备记录失败及准备后撤权/来源变化阻止发布，回复丢失后两日常模式明确对账、历史权限到期/新源码进程/无写、错pin/来源/目录/同内容新inode/残留链接/预算拒绝，完整对账文档接原能量/标签冻结/下一轮。单项公共恢复读取合同，不混独立清理写权限或真实执行；直接相关专项和静态/契约，外部缓存证据，本地清洁提交不推送；不晋升，整体goal active；TEST-1057：稳定源码主专项103与外部完整链4通过，29新增；六文件静态/内存编译和契约通过，初轮仅子进程fixture导入已修且记录保留；16文件精确本地清洁提交收据外置，不晋升/推送，完整文档调用者保存，残留别名清理后续，整体goal active |

## TASK-0454 原物化发布前身份锚点与显式只读对账

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0454 | core固定目录发布前身份回调与ops原物化prepared锚点，显式仅读对账原暂存身份匹配的最终文件，保留历史授权/原完整来源并形成可重读对账记录；不采用同字节替代文件、不重发/补写/删除 | codex | completed | L2_capability_slice | readiness/TASK-0454.md；ARCHITECTURE_MAP/03/02/04/08/14/15/16/17/23、core/ops规则及ADR-0007/0018，现file_output/pinned发布/原物化归档和0451-0453证据。缺入口RED；callback保存失败/返回非None/暂存或目录漂移阻止发布，原默认兼容；原发布回复丢失/空binary、明确锚点对账、hash/来源/历史授权/目录/不同inode同字节/链接别名/预算拒绝、新进程与已对账记录漂移拒绝；原core发布/ops非真实服务包及静态/契约。独立公共恢复边界单项，不混MCP权限发行/新写工具或真实执行，无子agent/安装/同步；外部验证，本地提交干净不推送，工程候选不晋升；TEST-1056：稳定源码1089通过、48新增，四文件静态/内存编译及契约通过；原准备与新进程仅读对账、历史权过期/无写/身份反例通过，RED保留；14文件本地清洁提交收据外置，不晋升/推送，MCP记录权限接入与残留暂存清理后续，整体goal active |

## TASK-0453 外部收集文件显式读取范围贯通能量与标签接续

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0453 | 显式当前collected_read_root限原收集文件读取，复用core现证据目录准入，贯通能量context/bind/restore/label、原published与materialized能量prepare、标签更新与下一轮准备；拒绝范围继承/越界/链接及来源漂移，不扩大CSV/queue/publication/model范围 | codex | completed | L2_capability_slice | readiness/TASK-0453.md；ARCHITECTURE_MAP/03/04/08/11/12/14/15/17/23、core规则及ADR-0007/0018，现worker_artifact_read_root/路径检查及0450-0452原来源证据。最近三项精确提交/源码摘要/XML核对；外部合成结果未声明范围RED、明确范围两日常模式接能量/标签冻结/下一轮准备、replay与新源码进程恢复；所有来源路径先准入、目录/链接/遗漏当前范围/伪造历史scope及其他数据路径逃逸拒绝；聚焦原能量/输入/标签/下一轮及静态/契约。一个显式读范围安全合同，独立于未知写/真实执行/科学review，不使用子agent，不安装同步，外部验证，本地提交干净不推送；TEST-1055：稳定源码直接相关312通过、31新增，九文件静态/内存编译及契约通过；最初外部evidence同候选两状态经原物化恢复接标签五行冻结/双组与下一轮，当前scope重放/新进程与越界反例通过，原RED保留；18文件本地清洁提交收据外置，工程候选不晋升/不推送，整体goal active |

## TASK-0452 原物化回执接入已发布状态能量准备

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0452 | 原completed/runtime/首次collection与七份固定物化回执仅读恢复，推导原完整产物/运行/文件映射并复用已发布状态能量准备，拒绝调用者重填身份及混用/漂移；接已有标签/冻结/下一轮链验证 | codex | completed | L2_capability_slice | readiness/TASK-0452.md；ARCHITECTURE_MAP/03/04/07/08/11/12/14/15/23、core规则、ADR-0007/0018，0449-0451证据和现prepare_published_state_collection/collected_label_update/round_preparation。最近三项已提交源码摘要和专项XML核对；缺入口RED、两日常模式/七回执/范围预算/错绑/来源或目录文件漂移/新进程仅读；复用已有标签更新/冻结/下一轮合成接续，聚焦直接回归和静态/契约。独立只读来源组合公共合同，不混外部结果读取范围扩张或科学review/真实执行；无子agent/安装/同步，外部证据，本地提交干净不推送；TEST-1054：稳定源码直接相关150通过、14新增，五文件静态/内存编译及仓库契约通过；同一原候选两状态经物化回执恢复接标签五行冻结和下一轮准备，双组列与来源保持；原RED/夹具失败保留，精确14文件本地提交清洁收据外置，不晋升/不推送，整体goal active |

## TASK-0451 原归档本地物化接入日常项目工具

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0451 | 原完整归档的原文件名无覆盖物化/仅读恢复接日常源码工具，独立当前local/materialize项目权限及发布前后来源复核，复用原固定目录与回执 | codex | completed | L2_capability_slice | readiness/TASK-0451.md；ARCHITECTURE_MAP/03/02/04/08/14/15/16/17/23、core/ops规则和ADR-0007/0018；0448-0450及原materialize/read/issuer/记录组合。最近三专项、缺工具RED、两日常模式/七文件/空binary/当前独立权限/精确目录命令/预算/链接覆盖拒绝、发布前后撤权/来源漂移/回复及记录中断不重发、历史过期仅读与新进程，原能量入口接续；ops非服务包及直接工具回归、静态/契约。新本地物化操作为独立公共权限边界，必要发布复核回调同属该边界；无真实执行/安装/同步/子agent，外部证据，本地提交干净不推送；TEST-1053：稳定源码直接回归234/运维非服务970，共1204通过、79新增；六文件静态/内存编译及仓库契约通过，原基线导入/fixture/断言中间失败保留，七文件能量接续与新进程仅读通过，精确16文件提交清洁收据外置；仅工程候选不晋升，完整标签/下一轮与未知写对账继续 |

## TASK-0450 原产物归档与恢复接入日常项目工具

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0450 | 原已完成状态的有界字节归档/只读恢复接日常源码工具；原issuer派生独立当前本地archive权限，现ArtifactStore及持久检查点保留未知写保护，不混本地物化 | codex | completed | L2_capability_slice | readiness/TASK-0450.md；ARCHITECTURE_MAP/03/02/04/08/14/15/16/17/23、core/ops规则、ADR-0007/0018、0447-0449与现ml_training_publication存储/记录组合；近三项专项基线，缺工具RED，原七文件/空binary/两日常模式/当前读写权限/路径预算/完整及部分恢复/未知不重发/漂移/新进程仅读；原权限/读取/归档/记录直接回归，静态/契约。独立公共归档与权限投影合同，不混物化/真实运行/安装/同步/子agent；外部证据，本地提交干净不推送；TEST-1052：主回归529 passed，严格预算补充10 passed，共61新增；四文件静态/编译与仓库契约通过，209基线/RED及中间失败保留；新进程仅读/未知写保护和当前权限续写通过，精确提交清洁收据外置，仅工程候选，不晋升，物化工具与完整标签组合继续 |

## TASK-0449 原清单单产物字节接入日常项目工具

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0449 | 完成固定状态的原清单单产物字节接入源码工具；复用当前项目lease自动精确票据和原runner读取，重验原完整来源/运行/命令/文件范围及预算，不自动授予归档或落盘权 | codex | completed | L2_capability_slice | readiness/TASK-0449.md；ARCHITECTURE_MAP/03/02/04/08/14/15/16/17/23、core/ops规则与ADR-0007/0018，0445-0448及原fixed-state lifecycle/reconciliation/issuer；最近0446-0448专项，缺工具RED，assist/reproducible假传输原空/binary/权限/范围/预算/漂移/失败/重启和源码工具调用；原权限/对账与直接字节/归档回归，Ruff/格式/内存编译与仓库契约。本项独立新公共字节读取权限合同，不混后续归档/本地物化工具权限；无真实运行/安装/同步/子agent，外部证据，本地提交干净不推送；TEST-1051：最终403 passed，59新增，四文件静态/编译及仓库契约通过；159基线/入口及错误输出RED/fixture中间失败保留，原七文件及新源码进程恢复/三库不变通过，精确提交清洁收据外置；仅工程候选，归档/物化工具组合仍开放 |

## TASK-0448 归档产物无覆盖本地物化与能量接续

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0448 | 原完整归档按独立当前本地写权限物化到明示既有目录，固定目录句柄拒绝链接/替换/覆盖，原身份与回执恢复保持，合成七文件接原能量绑定 | codex | completed | L2_capability_slice | readiness/TASK-0448.md；复用ARCHITECTURE_MAP/03/02/04/08/14/15/16/17/23、core/ops规则与ADR-0007/0018，0444-0447及core file_output；最近0445-0447专项，缺入口RED，空/binary/权限/预算/根与文件链接/替换/已有目标/原始身份/中断/新进程仅读和七文件能量联调；原文件发布/ops非服务包及直接存储/能量回归，静态/契约。公共本地物化操作独立，不混MCP权限发行或真实传输，禁止子agent，本地提交干净不推送；TEST-1050：运维非真实服务包+原发布/存储/能量直接回归1079 passed，3集成项排除、两真实服务模块忽略，89新增；4文件Ruff/格式/内存编译及仓库契约通过；160基线/2缺入口RED/18初验/89扩展/87专项，夹具目录与命名空间中间失败保留；新源码进程仅读/七原文件能量接续通过，完整精确提交清洁收据外置。仅工程候选，不晋升/不宣称全core通过 |

## TASK-0447 原产物字节归档与检查点恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0447 | 原字节读取→原ArtifactStore原始内容和来源描述归档；当前逐对象权限、写前意图/已确认前缀检查点与只读恢复，未知写入不自动重发 | codex | completed | L2_capability_slice | readiness/TASK-0447.md；复用ARCHITECTURE_MAP/03/02/04/08/14/15/16/23、ops/core规则及ADR-0007/0018，原0443-0446和现多对象发布检查点模式；最近三任务专项，缺归档RED，二进制/空内容/来源回执/权限/部分完成/未知写入/检查点与对象漂移/新进程只读恢复，ops非服务包及直接存储恢复回归、静态/契约；独立归档公共操作，不混本地物化或MCP权限扩展，禁止子agent，本地提交干净不推送；TEST-1049：运维非真实服务包及3份直接存储/恢复专项1031 passed、3集成项排除；最终异常准入证据补充后新归档61 passed；2文件Ruff/格式/内存编译与仓库契约通过；124基线/45及153扩展/61新增，原RED及中间失败保留，精确提交清洁收据外置，仅读新进程/当前续写与未知不重发验证，不晋升 |

## TASK-0446 合法空产物接入共享归档

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0446 | 修复共享归档请求拒绝合法零字节产物；复用原本地与S3适配器、哈希/清单/权限/不可覆盖检查，为原始字节持久归档解除上游阻塞 | codex | completed | L2_capability_slice | readiness/TASK-0446.md；复用ARCHITECTURE_MAP/03/02/04/08/14/15/23、core/ops规则及ADR-0007/0018和原0443-0445证据；最近三个专项基线，空内容RED，核心准入/本地读回重启重试拒绝/内存S3保留版本和权限，受影响存储测试、静态与契约；共享请求接纳边界独立提交，不混新增归档操作或真实传输，无服务/安装/子agent，本地提交干净不推送；TEST-1048：199 passed，1真实服务项排除；7新增空产物检查；4文件Ruff/格式/内存编译和仓库契约通过；122基线/6失败RED保留；核心包354通过/2缺历史失败后中止不算全包通过，精确提交清洁收据外置，不晋升 |

## TASK-0445 按原终态清单有界读取产物字节

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0445 | 原持久runner按首次终态清单和当前独立collect命令权限读取单文件原始字节，固定程序拒绝链接/非普通文件/漂移并核对原hash/size；保留原产物身份与历史，不写本地文件/存储 | codex | completed | L2_capability_slice | readiness/TASK-0445.md；03/04/08/14/15/16/17/23、ops规则与ADR-0007/0018，原0443恢复和现有manifest/OpenSSH/上传器比较；最近0442-0444专项，缺字节入口RED、假传输/外部SQLite/本地固定程序、当前权限/预算/来源/严格响应/重启/中断与原runner直接回归；ops非真实服务包验收、触及静态/契约；新远端读取命令边界独立，不混归档写入/工具执行权限，无真实运行/SSH/SLURM/远端/安装/子agent，本地提交干净不推送；TEST-1047：最终运维包非真实服务路径及2份直接恢复专项956 passed/0失败错误跳过（XML 102.717s），73新增；4文件Ruff/格式/内存编译及仓库契约通过；77基线/169扩展/73新增专项，缺方法及存储单位RED保留；3集成项/两真实服务模块排除，精确14文件提交清洁收据外置，仅工程候选不晋升 |

## TASK-0444 原收集输入角色接入准备输入绑定

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0444 | 原固定状态恢复清单保留input角色，仅在完整准备输入绑定/原哈希大小运行身份及本地字节重验下进入原能量绑定；未绑定与输出角色仍严格，原历史/计划不改写 | codex | completed | L2_capability_slice | readiness/TASK-0444.md；复用架构/03/02/04/07/08/14/15/16/17/23及ADR-0007/0018，06/11/12、VASP规则，原0385/0386/0443链；最近0441-0443专项，已保存角色RED，源工具恢复→原收集准备→能量绑定及新进程读回、角色/输入/本地字节反例，VASP包和直接工具专项/静态/契约；公共角色消费边界单独任务，不混真实传输/权限/科学默认，无真实运行/安装/子agent，本地提交干净不推送；TEST-1046：最终VASP包及4份直接源码工具专项789 passed/0失败错误跳过（XML 304.226s），27新增；3文件Ruff/格式/内存编译及仓库契约通过；160基线、7失败角色RED与97聚焦，公开绑定/新源码进程恢复完整原bundle，精确13文件提交清洁收据外置，仅工程候选不晋升 |

## TASK-0443 完成收集回执的持久保存与恢复接线

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0443 | 原底层成功终态收集在队列完成前保存完整清单/请求/授权及原提交绑定；重启只读恢复，原固定状态对账返回完整原回执供后续本地校验使用 | codex | completed | L2_capability_slice | readiness/TASK-0443.md；04/07/08/14/15/16/17/23、ops规则与ADR-0007/0018，复用0424/0434/0442及0385/0386来源设计；最近0440-0442专项，丢失完整清单RED、保存中断/读回/漂移/权限/新进程及源码工具终态恢复；聚焦原runner/adapter/对账与包级非服务测试、静态/契约；独立收集持久合同，不混字节下载/新权限/科学或真实运行，禁止子agent，本地提交干净不推送；TEST-1045：最终运维包非真实服务路径及3份直接专项934 passed/0失败错误跳过（XML 163.318s），26新增；4文件静态/格式/内存编译及仓库契约通过；205基线，保存/工具RED、中间非法请求兼容失败及下一项角色RED保留；3集成项及两份真实服务模块排除，精确13文件清洁提交收据外置，仅工程候选不晋升 |

## TASK-0442 底层恢复的已观察提交与写回完整性

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0442 | 原底层runner已观察完整提交上下文不得消失/改写，允许同意图pending接受；写确认和独立读回绑定I/O前原JSON，保留当前操作权限与未知不重提 | codex | completed | L2_capability_slice | readiness/TASK-0442.md；复用0424原恢复设计、04/07/08/14/16/23、ops规则和ADR-0007/0018；最近0439-0441专项238基线，合成记录漂移/消失/写回调RED，假存储端口/外部SQLite及原runner/adapter恢复直接回归，聚焦静态/契约；单一底层提交来源边界，不混新权限/远端执行，无真实运行/服务/安装/子agent，本地提交干净不推送；TEST-1044：最终运维包非真实服务路径及3份直接恢复专项939 passed/0失败错误跳过（XML 21.923s），30新增；2文件静态/格式/内存编译及仓库契约通过；238基线/127聚焦，27失败/1通过原RED和中间文案失败保留，3服务集成项及两份真实服务模块排除，精确10文件提交清洁收据外置，仅工程候选不晋升 |

## TASK-0441 未决占用恢复的原快照与读回身份

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0441 | 原内存/SQLite claim恢复完整快照与campaign读回按既有JSON身份核对，隔离历史lookup参数，防来源类型混同或回调修改原期望；保持当前权限/未知占用/完成证据门 | codex | completed | L2_capability_slice | readiness/TASK-0441.md；04/07/08/14/15/23、core/campaign规则与ADR-0018，复用原0427恢复设计和0440官方JSON证据；最近0438-0440专项，嵌套类型快照/授权回调/读回/lookup变更RED，内存/外部SQLite及原claim恢复/当前权限/固定状态工具直接回归，聚焦静态/契约；单一恢复来源边界不混底层runner或新权限/执行，无真实运行/服务/远端/安装/子agent，本地提交干净不推送；TEST-1043：最终编排包非真实服务测试及8份队列/恢复直接专项1661 passed/0失败错误跳过（XML 171.693s），108新增；3文件静态/格式/内存编译及仓库契约通过；205基线/196聚焦，104失败/4通过原RED保留，12个服务项排除，精确11文件提交清洁收据外置，仅工程候选不晋升 |

## TASK-0440 候选入队确认与重复恢复的完整来源核对

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0440 | 原ML候选绑定在已存在/竞争恢复/首次写入三条路径核对完整JSON任务规格，冻结I/O前身份并重验返回记录；保留顶层入队时间例外和当前任务进展 | codex | completed | L2_capability_slice | readiness/TASK-0440.md；04/07/08/14/15/23、campaign/core规则及ADR-0018；最近0437-0439专项，类型漂移与首次返回错绑RED，内存/外部SQLite及假端口拒绝边界，原候选/反馈/源码入队和准备回归，聚焦静态/契约；独立入队来源完整性边界，不混底层runner/claim恢复或新执行工具，无真实运行/远端/安装/子agent，本地提交干净不推送；TEST-1042：最终编排包非真实服务测试及8份直接调用专项1430 passed/0失败错误跳过（XML 204.930s），67新增；2文件静态/格式/内存编译及仓库契约通过；181基线/77聚焦，误选真实PostgreSQL连接拒绝已保留，最终排除integration/real_compute，精确10文件提交清洁收据外置，仅工程候选不晋升 |

## TASK-0439 上层运行适配器完整恢复上下文的 JSON 身份

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0439 | 修复原adapter接受读取/重放/缓存及写回上下文的类型混同，已观察前缀包括完整authorization_binding；原字段/权限/未知保护不变 | codex | completed | L2_capability_slice | readiness/TASK-0439.md；复用04/07/08/14/15/23、campaign/core规则和ADR-0018及0438规范摘要证据；最近0436-0438专项，接受读取RED，合成runner/外部SQLite验证直接与物化来源、完整原意图/绑定/前缀/写回/回调漂移，原持久恢复和固定状态链；聚焦静态/契约。原adapter来源完整性独立边界，不混queue/底层比较或新执行工具，无真实运行/远端/安装/子agent，本地提交干净不推送；TEST-1041：最终12份直接专项526 passed/0失败错误跳过（XML 250.768s），63新增；4文件静态/格式/内存编译及仓库契约通过；外部精确12文件提交/清洁收据，仅工程候选不晋升 |

## TASK-0438 持久派发来源与回执的精确 JSON 身份

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0438 | 修复共享持久dispatcher请求重放、已观察前缀、完成写入与回执/读回的普通相等比较；类型变化拒绝复用/确认，不改字段或续权，不重提未知任务 | codex | completed | L2_capability_slice | readiness/TASK-0438.md；01/02/04/07/08/14/15/23、core/campaign规则和ADR-0018；最近0435-0437专项，原共享路径类型混同RED，合成runner/外部SQLite的重放、恢复、读取漂移、伪回执和原恢复接续；聚焦静态/契约。来源完整性检查独立边界，不混adapter/底层/队列其他比较或新执行功能，无真实运行/远端/安装/子agent，本地提交干净不推送；TEST-1040：最终11份直接专项561 passed/0失败错误跳过（XML 228.545s），75新增；3文件静态/格式/内存编译及仓库契约通过；外部精确11文件提交/清洁收据，仅工程候选不晋升 |

## TASK-0437 已接受固定状态的未决占用恢复入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0437 | 以原完整接受记录和独立当前项目observe权限，只修复单个原占用的派发路由与queue运行绑定；不查询/提交/释放未知占用，可接原对账工具 | codex | completed | L2_capability_slice | readiness/TASK-0437.md；复用ARCHITECTURE_MAP/03/04/07/08/14/15/16/17/23、core/campaign/ops规则及ADR-0007/0018；最近0434-0436专项，缺入口RED，合成首次提交中断/原持久接受/当前独立权限/外部SQLite恢复、新进程/重复/未知/漂移/并发与原对账接续，聚焦静态/契约。局部恢复权限和工具为同一独立操作边界，不混首次提交/远端读取/暂存下载/取消日志，无真实执行/安装/子agent，本地提交干净不推送；TEST-1039：最终8份直接专项378 passed/0失败错误跳过（XML 353.333s），43新增；4文件静态/格式/内存编译与仓库契约通过，外部精确12文件提交/清洁收据，仅工程候选不晋升 |

## TASK-0436 固定状态首次提交的显式工具入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0436 | 原来源检查/具体物化/当前项目提交权限与三层持久状态接单任务首次派发工具，精确选择原READY任务，已有run/claim不重提，可接原结果对账 | codex | completed | L2_capability_slice | readiness/TASK-0436.md；复用ARCHITECTURE_MAP/03/04/07/08/14/15/16/17/23、core/campaign/ops规则和ADR-0007/0018；最近0433-0435专项，缺工具RED，源码工具/假executor/外部SQLite首次提交、重复/未知/权限来源路径预算配置漂移、新进程与原查询收集接续；静态/契约。独立首次提交操作边界不混批，不新授暂存/下载/取消/日志/重试，无真实执行/远端/安装/子agent，本地提交干净不推送；TEST-1038：最终11份直接专项392 passed/0失败错误跳过（XML 359.588s），37新增；4文件静态/格式/内存编译与仓库契约通过，外部精确12文件提交清洁收据，仅工程候选不晋升 |

## TASK-0435 原队列精确选择单任务派发

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0435 | 原campaign派发增加可选精确task_id筛选，在limit前选择；未知占用冲突只读呈现，不派发同组其他任务，保持原claim/权限/接受与未知保护 | codex | completed | L2_capability_slice | readiness/TASK-0435.md；复用ARCHITECTURE_MAP/03/04/07/08/14/15/16/23、core/campaign规则和ADR-0007/0018；最近0432-0434专项先验，精准选择RED，内存/仓库外SQLite、优先级/范围/依赖/占用/权限/重启/竞争和原派发回归，聚焦静态/契约；首次工具入口缺此前置，公共调用边界单独提交不混批，无真实运行/远端/安装/子agent，本地提交干净不推送；TEST-1037：最终10份直接专项478 passed/0失败错误跳过（XML 26.555s），42新增；2文件静态/格式/内存编译与仓库契约通过，外部精确10文件提交清洁收据，仅工程候选不晋升 |

## TASK-0434 已接受固定状态的显式结果对账入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0434 | 源码工具入口复用原检查/持久上下层/当前查询收集权限和campaign对账，显式选择原已接受固定状态，更新原队列；不派发或补造未知运行 | codex | completed | L2_capability_slice | readiness/TASK-0434.md；04/07/08/14/15/16/17/23、core/campaign/ops规则及ADR-0007/0018，复用已读；最近0431-0433专项，源工具假executor/仓库外SQLite恢复查询收集与原queue完成、重复/无权/路径来源配置漂移/部分失败；当前运行profile由应用提供，不从请求执行任意本机程序；聚焦静态/契约。独立工具操作边界不混批，无真实执行/远端/安装/子agent，本地提交干净不推送；TEST-1036：最终11份直接专项415 passed/0失败错误跳过（XML 394.063s），38新增；4文件静态/格式/内存编译与仓库契约通过，外部精确12文件/提交清洁收据，仅工程候选不晋升 |

## TASK-0433 当前项目授权接固定状态查询与收集

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0433 | 原已接受固定状态以当前项目observe/collect内部票据接原适配器和持久底层运行器；完整来源/handle/收集计划绑定、精确命令和当次父授权重验，不借旧提交权限续权 | codex | completed | L2_capability_slice | readiness/TASK-0433.md；复用04/07/08/14/15/16/17/23、core/campaign/ops规则和ADR-0007/0018；最近0430-0432专项、原状态派发后双层重启/当前查询/完整七文件收集/队列完成，过期撤销/来源/路径/命令/产物/预算/读取漂移拒绝，聚焦静态/契约；独立只读生命周期授权边界，不混取消/日志/执行入口/远端暂存，无真实运行/远端/安装/子agent，本地提交干净不推送；TEST-1035：547最终/53新增、204基线/107扩展，6文件静态/格式/内存编译与契约通过；两个RED已修复，外部精确14文件提交清洁收据，仅工程候选不晋升 |

## TASK-0432 当前项目授权接固定状态派发权限

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0432 | 现有项目lease可选明确五类资源/runner界限；只读重验原内部submit票据及当前父授权，完整原任务绑定接原固定状态物化、假派发和接受恢复 | codex | completed | L2_capability_slice | readiness/TASK-0432.md；04/07/08/14/15/16/17/23、相关包规则及ADR-0007/0018；TEST-1034：最近0429-0431专项147 passed，明确界限RED，最终11模块489 passed/57新增，5文件静态/格式/内存编译及契约；两模式/来源/范围/过期撤销/五类与整组预算/精确命令产物/读取漂移/无写拒绝；原HEAD默认cancel复现后仅修正旧测试，生产默认不变。外部精确13文件提交/清洁收据，独立授权边界不混批，无新发行器/MCP执行入口/真实运行/远端/安装/子agent，不晋升，整体goal继续，本地提交干净不推送 |

## TASK-0431 原队列来源绑定独立当前派发权限

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0431 | 显式绑定完整原队列规格与独立当前操作票据，接原queue/dispatcher/具体物化器及adapter持久恢复，保持入队权限和来源不变 | codex | completed | L2_capability_slice | readiness/TASK-0431.md；04/07/08/14/15/16/23、core/campaign规则、ADR-0007/0018；最近0428-0430专项155 passed；TEST-1033最终11模块571 passed/0失败错误跳过（XML 99.417s），53新增，8文件静态/格式/内存编译及契约通过；原工具固定状态队列经不同ID当前权限到假runner/重启/七文件收集，来源类型/操作/预算/过期/绑定漂移拒绝；独立授权边界不混批，无权限发行/真实执行/远端/安装/子agent，外置精确19文件/提交清洁收据，本地提交干净不推送，不晋升 |

## TASK-0430 已发布固定VASP状态的具体物化实现

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0430 | 复用发布恢复检查，将原claim、候选来源、固定输入及显式已暂存运行配置物化到原adapter；完整收集计划及重启恢复 | codex | completed | L2_capability_slice | readiness/TASK-0430.md；复用04/07/08/14/15/16/23和ADR-0007/0018、相关包规则；最近0427-0429专项178 passed；TEST-1032：最终9份直接专项444 passed/0失败错误跳过（XML 346.617s），65新增及2个强化原链联调用例；4文件Ruff/格式/内存编译和仓库契约通过。外置精确14文件收据、直接本地提交后干净，不推送；无真实执行/远端/安装/子agent，不晋升 |

## TASK-0429 固定队列任务接原适配器的显式物化派发

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0429 | 应用显式配置物化器，保留原claim/整份任务源并在底层提交前保存完整物化请求/收集计划；原队列无需改规格，重启及未决恢复不重新物化或提交 | codex | completed | L2_capability_slice | readiness/TASK-0429.md；04/07/08/14/15/16/23、core/campaign规则和ADR-0007/0018；最近0426/0427/0428专项、工具生成状态队列到原dispatcher/adapter合成派发收集、来源/回调/上下文冲突与并发中断、TEST-1031：1233最终/29新增，6文件静态/格式/内存编译及契约、外部精确16文件/提交清洁收据；应用物化合同独立边界不混批，仅工程验收不晋升，本地提交干净不推送 |

## TASK-0428 从适配器已保存接受结果修复未决派发路由

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0428 | 适配器独立只读核实完整已接受提交/收集上下文；调度器在原完整意图和当前授权下显式修复本地路由，再接原claim恢复，不重新提交 | codex | completed | L2_capability_slice | readiness/TASK-0428.md；04/07/08/14/15/16/23、core/campaign规则、ADR-0007/0018；最近0425/0426/0427专项，跨层最终写前中断RED、权限/身份/来源/收集计划冲突、CAS及写中断、新进程恢复和原直接回归，TEST-1030：1204最终/61新增，8文件静态/格式/内存编译及契约，外部精确18文件/提交干净收据；仅合成工程验收不晋升，本地提交后干净，不推送 |

## TASK-0427 已接受派发结果接回未决队列占用

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0427 | 队列占用身份绑定完整派发请求；独立只读恢复端口读取持久接受结果，本地队列事务核对完整占用/规格及当前queue.dispatch授权后接续原收集门，不提交或释放未知任务 | codex | completed | L2_capability_slice | readiness/TASK-0427.md；04/07/08/14/15/16/23、core/campaign规则及ADR-0007/0018，复用已读；最近0424/0425/0426专项202 passed；接受结果与queue绑定间中断RED，重启/当前权限/完整来源与claim冲突、并发及写中断、未知/旧记录保持、完成收集和依赖释放、新源码进程及直接回归，TEST-1029：1143最终/88新增，9文件静态/格式/内存编译与契约，外部精确19文件/提交干净收据；仅合成工程验证不晋升，本地提交后干净，不推送 |

## TASK-0426 本地调度器持久路由恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0426 | 现有本地调度器显式持久完整派发意图/接受路由，重启后接已恢复adapter执行查询/取消/收集；当前派发授权、唯一运行身份和未知不重发保持 | codex | completed | L2_capability_slice | readiness/TASK-0426.md；04/07/08/14/16/23、core/campaign规则及ADR-0007/0018，原已读复用；最近0423/0424/0425专项先验；三层重建、新进程、精确重读、授权/来源/配置漂移、CAS竞争/写中断与原派发不确定性/队列响应聚焦回归，TEST-1028：735最终/59新增，3文件静态/格式/内存编译与契约，外部精确13文件/提交干净收据；未决claim接管另项，仅合成工程验证不晋升，本地提交后干净，不推送 |

## TASK-0425 上层运行适配器持久恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0425 | core持久端口保存上层完整提交/收集上下文及容量意图，按当前应用回调解析逐操作授权；新实例接已持久底层运行器恢复四操作，未决不自动重发 | codex | completed | L2_capability_slice | readiness/TASK-0425.md；04/07/08/14/16/23、campaign/ops规则与ADR-0007/0018，复用已读；最近0422/0423/0424专项先验；上下层同重建/当前授权/并发与中断/冲突/容量/完整来源/原响应规则聚焦验收；TEST-1027：451最终/66新增，3文件静态/格式/内存编译与契约通过，外部精确13文件/提交干净收据；内存dispatcher路由和未决claim接管仍独立，不晋升，本地提交后干净，不推送 |

## TASK-0424 底层运行器的持久运行恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0424 | 复用core持久状态端口，底层SSH/SLURM运行器显式选择命名空间后保存提交意图及完整接受结果，新实例严格恢复原handle/目标/工作目录并保留逐操作当前授权；不确定提交不自动重试 | codex | completed | L2_capability_slice | readiness/TASK-0424.md；04/07/08/14/16/23、ops规则及ADR-0007/0018；最近0421/0422/0423专项141 passed，假传输与仓库外SQLite的重启/四生命周期/意图竞争/中断/来源绑定/授权拒绝；TEST-1026：385最终/77新增，2文件静态/格式/内存编译与契约通过，精确12文件/提交干净收据外置。上层adapter仍独立缺口，仅工程验收，不晋升，本地提交后干净，不推送 |

## TASK-0423 父任务进展后的状态组入队恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0423 | 原持久入队意图核对后恢复固定状态组，允许父任务和已存在状态进展，补入缺失任务；无原意图仍走首次规划，原来源/整组规格/预算与当次enqueue-only授权重验，原操作及记录格式保持 | codex | completed | L2_capability_slice | readiness/TASK-0423.md；04/06/07/08/14/15/17/23、core/campaign/ML/VASP规则与ADR-0011/0012/0018，复用本会话已读；最近0420/0421/0422专项；原handler父进展RED，项目内两模式/外部普通电化学四组合，0/部分/完整入队与证据中断、新源码进程和并发；无意图/冲突/范围/来源/计划/组规格漂移拒绝，写边界进展/漂移及只读授权路径不建目录；静态/契约和直接专项，TEST-1025：134基线/50首绿/127扩展/最终360 passed，55新增及四组合通过，3文件静态/格式/内存编译与契约、源码/提交干净核对见外部receipt；仅合成工程验收不晋升，整体目标继续，本地提交干净，不推送 |

## TASK-0422 已入队状态在父任务进展后发布与恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0422 | 输入发布复用已承诺组的原来源/固定输入恢复，接受父任务和兄弟状态正常进展，选中状态仍必须未派发；写入各边界重验来源和整组规格，保持绑定与部分文件恢复 | codex | completed | L2_capability_slice | readiness/TASK-0422.md；04/06/07/08/14/15/17/23、core/campaign/ML/VASP规则及ADR-0011/0012/0018，复用本会话已读；最近0419/0420/0421专项；父任务运行/完成后首次发布、逐文件部分恢复/新进程及写边界进展、项目内/外部普通电化学两模式；原绑定/null兼容、全路径先验、来源/规格/选中状态漂移拒绝、收集/标签证据保持；聚焦静态/契约及直接专项，TEST-1024：135基线/短验2/最终391 passed，46新增及四组合全绿；3文件静态/格式/内存编译和契约通过，过程/源码/提交干净核对见外部receipt，仅合成工程证据不晋升，独立生命周期及全面目标继续，本地提交干净，不推送 |

## TASK-0421 外部模型与预测接原下一轮评估

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0421 | 原下一轮评估显式读取外部模型/预测，规范当前目录绑定评估身份和恢复，原收集反馈/分组/预算重验与下游导入排序保持 | codex | completed | L2_capability_slice | readiness/TASK-0421.md；04/06/07/08/11/12/15/17/23、core/campaign/ML/VASP规则及ADR-0011/0012/0018，复用本会话已读；最近0418/0419/0420专项；外部不透明模型/转存预测→固定下一轮评估→原候选导入/排序/恢复；两模式及路径/file URI、范围/全路径先验、来源/分组/预算/队列漂移、规范化/null旧结果及新源码进程无模型/写入恢复；聚焦静态/契约及直接相关专项，TEST-1023：126基线/95首绿/最终444 passed，40新增和四组合全绿；2文件静态/格式/内存编译及契约通过，源码/提交干净核对见外部receipt；仅合成工程证据不晋升，生命周期及全面目标继续，本地提交干净，不推送 |

## TASK-0420 外部已发布状态接原只读收集与标签冻结

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0420 | 收集入口显式接纳当前读取范围，与保存准备的规范目录相等后恢复原来源/固定输入/队列/发布文件，复用独立审查和反应标签冻结，不从历史清单授予权限 | codex | completed | L2_capability_slice | readiness/TASK-0420.md；04/06/07/08/11/12/14/15/17/23、core/campaign/ML/VASP规则及ADR-0011/0012/0018，复用本会话已读；最近0417/0418/0419专项；原CLI假模型→外部状态发布→完成收集/独立审查绑定/两状态电化学标签及分组冻结；范围/历史目录/全路径先验、来源/环境/清单/输出/队列漂移、规范化/null兼容、父任务进展及新源码进程无模型/写入恢复；静态/契约及直接相关回归，TEST-1022：最近三项110 passed、扩展48 passed、最终380 passed/0失败错误跳过，48新增及两组四组合全绿；2文件静态/格式/内存编译与契约通过，外部receipt含源码/提交干净核对；合成工程验收不晋升，下一轮/全面目标继续，本地提交干净，不推送 |

## TASK-0419 外部状态任务接原可恢复输入发布

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0419 | 原状态输入发布显式接纳外部来源、规范目录绑定原操作/发布清单与恢复，写入前及任务绑定/成功报告前重验固定计划及来源，保留部分文件恢复与收集默认范围 | codex | completed | L2_capability_slice | readiness/TASK-0419.md；04/06/07/08/14/15/17/23、core/campaign/ML/VASP规则及ADR-0011/0012/0018，复用本会话已读内容；最近0416/0417/0418专项；原CLI假模型→外部状态队列→合成POTCAR/原发布及恢复；普通/电化学两模式、范围/全部路径先验、来源/环境/结构/任务漂移、规范化/null兼容、写边界来源漂移保留前缀、逐文件中断与新源码进程恢复/并发；无模型/队列写/runner，收集默认不扩权；静态/契约及直接相关回归，TEST-1021：最近三项94 passed、扩展47 passed、最终349 passed/0失败错误跳过，47项新增及四组合全绿；2文件静态/格式/内存编译与契约通过，外部receipt含过程/源码摘要/提交干净核对；合成工程验收不晋升，收集/下一轮及全面目标继续，本地提交干净，不推送 |

## TASK-0418 外部状态队列接入原只读进展检查

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0418 | 原状态检查显式读取外部来源，共用输入恢复选择性传目录并重建准备摘要绑定，保留原队列进展观察及后续默认范围 | codex | completed | L2_capability_slice | readiness/TASK-0418.md；04/06/07/08/14/15/17/23、core/campaign/ML/VASP规则及ADR-0011/0012/0018，复用本会话已读内容；最近0415/0416/0417专项；原CLI假模型→外部状态组→只读检查/进展与新源码进程恢复；范围/source/pool/queue/sidecar先验、来源/摘要/结构/任务漂移、规范化/null旧身份、无模型/产物write/可变队列/runner及字节mtime保持；共享恢复默认和收集/发布不扩权；静态/契约及直接相关回归，TEST-1020：最近三项93 passed、扩展133 passed、最终435 passed/0失败错误跳过，31项新增及四组合全绿；3文件静态/格式/内存编译与契约通过，外部receipt保留过程问题/源码摘要/提交后干净核对；合成工程验收不晋升。发布/收集/下一轮及全面目标继续，本地提交干净，不推送 |

## TASK-0417 外部状态计划接入原可恢复队列

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0417 | 原状态入队显式接纳外部排名计划，规范范围绑定原操作/意图/授权，持久授权后入队前重验，保持组恢复和后续共享默认范围 | codex | completed | L2_capability_slice | readiness/TASK-0417.md；04/06/07/08/14/15/17/23、core/campaign/ML/VASP规则及ADR-0011/0012/0018；TEST-1019：最近三项88 passed；收尾496 passed，32项新增及四组合全绿，0失败/错误/跳过；3文件静态/格式/内存编译及契约通过。原CLI假模型→外部计划→原SQLite及新进程/部分恢复；授权后与两状态间来源漂移停止、并发/冲突/幂等/进展保持、enqueue-only及旧null身份验收。后续发布/检查/收集默认不扩权，合成工程验证不晋升；本地提交干净，不推送，整体目标继续 |

## TASK-0416 外部排名接入VASP内存准备和状态计划

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0416 | 原只读候选内存准备及依赖状态计划显式读取外部排名，绑定准备摘要/计划与规范恢复请求，保持共享默认和写入口范围 | codex | completed | L2_capability_slice | readiness/TASK-0416.md；04/06/07/08/15/17/23、core/campaign/ML/VASP规则及ADR-0011/0012/0018；TEST-1018：最近0413/0414/0415专项97 passed；收尾336 passed，含31项新增及普通/电化学两模式四组合，0失败/错误/跳过；3文件静态/格式/内存编译及契约通过。原CLI假模型→排名→原队列→原VASP内存输入/状态计划与跨进程恢复，范围/来源/任务/结构/预算/摘要漂移拒绝，旧null兼容及写入口不扩权；合成工程验证不晋升。本地提交干净，不推送，整体目标继续 |

## TASK-0415 外部排名进入原历史候选重叠检查

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0415 | 原只读历史候选检查显式读取外部模型/预测，全部路径先验后恢复排名与原队列快照，声明绑定回执并可显式恢复 | codex | completed | L2_capability_slice | readiness/TASK-0415.md；04/06/07/08/15/17/23、core/campaign/ML包规则、ADR-0011/0012/0018；TEST-1017：最近三项98 passed；收尾623 passed，参数标记修正后四组合另4 passed，均0失败/错误/跳过；4文件静态/格式/编译及契约通过。合成工程验证，不晋升；后续准备/收集/下一轮评估范围与全面目标继续开放；本地提交干净，不推送 |

## TASK-0414 外部候选排名接入原可恢复队列

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0414 | 原队列准入显式消费外部排名产物范围，绑定原操作/授权意图，入队前重验外部来源，保留原单任务幂等和中断恢复 | codex | completed | L2_capability_slice | readiness/TASK-0414.md；04/06/07/08/14/15/17/23、core/campaign包规则、ADR-0011/0012/0018；TEST-1016：最近三项140 passed；收尾416 passed，28项新增全绿、0失败/错误/跳过；4文件静态/格式/编译及契约通过。仅合成工程验证，不晋升；后续检查/准备范围、调度/硬隔离与全面目标继续开放。本地提交并确认干净，不推送 |

## TASK-0413 日常只读评估与排名接收外部工作器产物

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0413 | 五个日常只读入口显式声明外部产物目录，保留原数据/候选池项目范围，支持原模型/预测来源校验与排名恢复 | codex | completed | L2_capability_slice | readiness/TASK-0413.md；TEST-1015 / INIT-0506；1997 passed、0失败/错误/跳过，40项新增全绿；04/06/08/15/17/23、core/ML包规则及ADR-0011/0012/0018；最近三项180 passed、原候选CLI→日常评估/导入/排名→新进程恢复与无声明/越界/漂移拒绝；不扩展有副作用入口、不改科学默认；验收后本地提交并确认干净，不推送 |

## TASK-0412 显式只读产物范围连接独立证据存储与候选工作器

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0412 | 原候选工作器请求显式声明一个证据根内的只读存储目录，摘要/原授权绑定；原数据和候选池限项目，原存储完整性/无写与恢复保持 | codex | completed | L2_capability_slice | readiness/TASK-0412.md；TEST-1014 / INIT-0505；1994 passed、1既有证据前提skipped、0失败/错误，40项新增全绿；04/06/08/13/14/15/17/23、core/ML/ops/CLI包规则、ADR-0011/0012/0018；最近三项基线、独立目录发布→原候选命令→导入排序/新进程只读恢复与越界/漂移/原票据拒绝；聚焦静态/契约；无真实模型/runner/远端或晋升，验收后提交保持干净，不推送 |

## 2026-10-30 已完成任务合并提交收尾

用户新增明确要求：该提交的提交，每项任务完成后工作区保持干净。此次收尾保护并提交原268项积累改动，覆盖TASK-0342至TASK-0411及仓库外环境布局说明；历史条目中的“未提交”保留为当时事实，由本收尾记录更新当前Git状态。TEST-1013 / INIT-0504记录合并验收；未创建或声称完成TASK-0412。整体目标仍active，独立证据根与候选工作器的读取范围衔接、调度/独立运行恢复、真实模型/科学/生产验收以及原全面审查仍开放。后续任务按验证、提交、干净检查收尾；不推送。

## TASK-0411 日常工具发布训练归档并持久保存恢复检查点

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0411 | 接原训练归档发布API到日常MCP工具，项目/证据范围先验，原存储授权、独占尝试记录与逐份确认检查点，显式恢复及无写重验 | codex | completed | L2_capability_slice | readiness/TASK-0411.md；TEST-1012；收尾1911 passed，最终宽证据根/原路径政策追加89 passed及原项目根等价专项；04/06/08/14/15/17/23、core/ML包规则、ADR-0011/0012/0018；0408/0409/0410基线151 passed、入口RED、普通/电化学assist/reproducible发布→原交接/跨源码进程及stdio恢复，故障/授权/来源/路径/未决/并发验收；静态/契约/旧dirty保护；独立证据根到项目内候选工作器的范围衔接仍开放，无真实模型/runner/远端/安装同步/晋升/提交 |

## TASK-0410 训练归档发布衔接验证评估与模型交接

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0410 | 复用原授权产物端口发布训练归档、独立模型和验证预测，调用原评估/交接；部分失败保留已确认回执，恢复先重读，结果可无模型库重验 | codex | completed | L2_capability_slice | readiness/TASK-0410.md；TEST-1011；1643 passed、0失败/错误/跳过/deselected，44项新增专项；04/06/08/11/12/14/15/23、ML包规则、ADR-0011/0012/0018；0407/0408/0409基线211 passed、缺入口RED，普通/电化学发布→原评估交接→假候选推理/排序及独立进程只读重验、部分/未决写入/授权/回执与来源漂移GREEN；静态/契约/旧dirty保护，无真实模型/runner/远端/晋升/提交 |

## TASK-0409 候选推理连接显式工作器并保存可恢复排序输入

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0409 | 原候选推理经统一命令与原工作器授权调用，原产物存储只读端口限项目范围，保存推理回执和原候选预测文件以接原导入/排序及独立进程恢复 | codex | completed | L2_capability_slice | readiness/TASK-0409.md；TEST-1010；1631 passed、1项原研究证据前提skipped、0失败/错误/deselected，47项本次专项全绿；04/06/08/14/15/17/23、core/ML/ops/CLI包规则、ADR-0011/0012/0018；0406/0407/0408基线207 passed、入口RED、假模型命令→多产物→原导入排序/新进程只读恢复GREEN、授权/来源/预算/不重跑与静态/契约/旧dirty保护；无真实模型/runner/远端/晋升/提交，0373历史缺失仍开放 |

## TASK-0408 显式训练工作器连接统一命令与可收集归档

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0408 | 统一命令经核心操作授权与外部执行记录调用ML插件工作负载，冻结清单接原训练/归档且输出可由原引擎重读，重复与失败不自动训练 | codex | completed | L2_capability_slice | readiness/TASK-0408.md；TEST-1009；收尾1613 passed、2项0373已知历史JSONL缺失failed、1项研究证据前提skipped、0 errors/deselected，31.521s；本次60项专项全绿；04/06/08/14/15/17/23、core/ML/CLI包规则、ADR-0011/0018；0405/0406/0407基线187 passed、缺入口RED、假模型命令→归档→原parse/analyze及新进程只读恢复、授权/来源/无覆盖/失败未决GREEN，静态/契约/旧dirty保护；仅当前进程工作器，无调度接线/硬资源隔离/真实模型或runner/远端/晋升/提交 |

## TASK-0407 提交响应绑定原请求后才接纳运行句柄

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0407 | 原核心重验提交响应并绑定请求/任务/运行配置与可选规范执行链，原campaign适配器接纳前消费；拒绝错误句柄且不改写已有运行，保留提交不确定与队列占用 | codex | completed | L2_capability_slice | readiness/TASK-0407.md；TEST-1008；1439 passed，104项本次新专项，12项外部集成deselected，0失败/错误/跳过，67.09s；04/06/07/14/15/17/23、core/campaign包规则、ADR-0011/0018；0404/0405/0406基线158 passed、错误句柄RED、合成提交/后续生命周期/原队列重开及不确定边界GREEN、相关聚焦/静态/契约/旧dirty保护；无真实runner/远端/模型执行，不提交推送 |

## TASK-0406 收集的随机森林归档接入原引擎分析

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0406 | 原ML引擎解析收集的训练归档，复用原归档来源/分组验证和误差算法，绑定运行/生产者/内容并输出验证集指标；保留原数值指标路径 | codex | completed | L2_capability_slice | readiness/TASK-0406.md；TEST-1007；1523 passed，43项本次新专项，0失败/错误/跳过/deselected，50.786s；04/06/08/14/15/17/23、ML包规则、ADR-0011/0012/0018；最近0403/0404/0405专项，原引擎归档拒绝RED、合成归档收集/解析/分析/独立进程重读与漂移拒绝、相关聚焦/静态/契约/旧dirty保护；不执行真实模型/runner，不提交推送 |

## TASK-0405 本地产物特殊字符路径的编码与不可变恢复

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0405 | 修复原本地ArtifactStore未编码文件URI导致特殊字符路径不能被原核心/ML工具读回；新写入使用标准库编码，旧哈希绑定清单只读/幂等重试保持身份与字节，拒绝其他引用替换 | codex | completed | L2_capability_slice | readiness/TASK-0405.md；TEST-1006；580 passed，46项本次新专项，0失败/错误/跳过/deselected，34.228s；04/08/09/14/15/17/23、ops包规则、ADR-0011/0012/0018；Python3.12 pathlib.as_uri；最近0402/0403/0404专项基线；原存储特殊路径RED/GREEN、读回/重启/幂等/旧清单身份及攻击性替换、ML原工具消费；相关存储/ML聚焦、静态/契约/旧dirty保护；只用合成外部临时存储/假模型，无真实执行/远端/安装同步/提交 |

## TASK-0404 原产物文件引用接入日常ML评估排序与队列

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0404 | 让既有ML工具接收原ArtifactStore返回的本地file URI，复用原解析器并在域读取前执行项目范围/符号链接检查；合成恢复模型结果经现有排序进入原可恢复队列 | codex | completed | L2_capability_slice | readiness/TASK-0404.md；TEST-1005；463 passed，69项本次新专项，0失败/错误/跳过/deselected，188.587s；04/06/08/14/15/17/23、core/ML包规则、ADR-0011/0012/0018；0401/0402/0403专项基线；原存储URI拒绝RED、原评估/排序/恢复/本地入队GREEN与恶意路径读取前拒绝；聚焦工具/域回归及静态/契约/旧dirty保护；仅假模型/合成外部临时存储队列，无真实执行、远端或产品授权扩张 |

## TASK-0403 恢复模型生成可重读的候选预测并连接原排序

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0403 | 显式恢复原模型，按冻结配方投影候选特征，生成逐树均值/未校准总体标准差及探索分数；原产物保存后接原导入/排序，只读恢复不执行模型 | codex | completed | L2_capability_slice | readiness/TASK-0403.md；TEST-1004；1419 passed，82项本次新专项，0失败/错误/跳过/deselected，41.355s；04/06/08/11/12/15/17/23、ML包规则、ADR-0011/0012/0018；0400/0401/0402专项基线、缺入口RED、假树预测到原排序及恢复/失败验收；ML包及直接相关core/ops、静态/契约/旧dirty保护；无真实模型加载/训练/推理或执行入口接线 |

## TASK-0402 原归档随机森林的受限模型恢复

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0402 | 在原归档/实际产物/评估交接重放后，按固定版本与默认信任类型恢复随机森林对象；拒绝自定义类型和异常容器，核对参数及拟合形状 | codex | completed | L2_capability_slice | readiness/TASK-0402.md；TEST-1003；1283 passed，98项新专项，0失败/错误/跳过/deselected，24.54s；04/06/08/15/17/23、ML包规则、ADR-0011/0012/0018；最近0399/0400/0401专项、缺入口RED、假加载器的实际对象恢复/失败/JSON进程恢复与攻击性容器/信任检查；ML包及原存储/相关工具回归、静态/格式/内存编译/契约/diff和224项旧dirty保护；不加载真实模型/训练/推理，不接执行入口或放宽原只读接口 |

## TASK-0401 归档评估结果显式交接到模型记录与候选排序

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0401 | 保留原计划模型引用，显式绑定实际存储模型，重放归档评估并派生原模型记录包和可供现有候选排序消费的训练评估预览 | codex | completed | L2_capability_slice | readiness/TASK-0401.md；TEST-1002；1185 passed，72项新专项，0失败/错误/跳过/deselected，21.11s；04/06/08/15/23、ML包规则、ADR-0011/0012/0018；最近0398/0399/0400专项基线、结果交接RED/GREEN、候选导入与排序实接、JSON/独立进程恢复、身份与来源漂移拒绝、ML包及直接相关接口回归、静态/格式/内存编译/契约/diff与220项旧dirty保护；仅合成数据/假模型/外部临时存储，不执行真实模型或外部登记 |

## TASK-0400 归档验证预测接入原逐行误差评估

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0400 | 核验归档及独立模型产物后生成原评估器可消费的验证预测，重读已保存预测并重算误差，支持请求/回执恢复 | codex | completed | L2_capability_slice | readiness/TASK-0400.md；TEST-1001；1113 passed，79项新专项，0失败/错误/跳过/deselected，18.55s；04/06/08/15/23、ML包规则、ADR-0011/0012/0018；最近三专项、原误差评估/产物读取/归档回归、独立进程重放及旧改动保护；仅合成数据/假模型/外部临时存储，不加载或执行真实模型 |

## TASK-0399 训练结果通过原产物接口归档与只读恢复

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0399 | 将内存训练结果序列化为单个不可变归档，复用原产物写入授权和读回摘要校验，恢复清单/模型字节/行预测 | codex | completed | L2_capability_slice | readiness/TASK-0399.md；TEST-1000；1010 passed，108项新专项，0失败/错误/跳过/deselected，10.31s；04/06/08/14/15/23、ML包规则、ADR-0011/0012/0018；合成来源/假估计器和仓库外临时本地存储；不加载模型/真实训练推理或晋升 |


## TASK-0398 冻结训练矩阵连接显式随机森林适配器

| Task | 工作切片 | Owner | Status | Level | 读取/验收与边界 |
|---|---|---|---|---|---|
| TASK-0398 | 模型专用适配器重验训练清单，显式参数/版本/种子/并行预算后消费固定训练行，验证预测保留行身份 | codex | completed | L2_capability_slice | readiness/TASK-0398.md；TEST-0999；886 passed，102项新专项，0失败/跳过/deselected，9.90s；04/06/08/15/23、ML包规则、ADR-0011/0018；假估计器记录调用/失败恢复、ML包及清单工具专项、静态/契约/差异与旧改动保护；不调用真实模型/runner、不授予执行权或晋升 |


## TASK-0397 冻结训练准备连接版本化清单与固定分区读取

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0397 | 从既有训练准备构造可重放输入清单，原ML引擎重验后接固定训练/验证矩阵，保留分组且排除测试分区 | codex | completed | L2_capability_slice | readiness/TASK-0397.md；TEST-0998；898 passed，59项本次新专项，0项deselected，0失败/跳过，pytest耗时66.87s；04/06/08/15/23、ML/core包规则、ADR-0011/0018；仅合成文件/假消费者，ML套件及相关输入/MCP测试、静态/契约/差异与旧改动保护；不训练、不授予执行权或晋升 |


## TASK-0396 终态容量释放在查询与取消间只记一次

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0396 | 修复数据库派发器的未终态取消/重复取消/轮询终态容量记账，共用行锁事务且不回退既有终态 | codex | completed | L2_capability_slice | readiness/TASK-0396.md；TEST-0997 / INIT-0503；1156 passed，70项本次新专项，12项外部集成deselected，0失败/跳过，pytest耗时2.26s；仅合成状态/内存假事务数据库与源SQL验收，不连接或迁移真实数据库，无真实执行或晋升 |


## TASK-0395 后续运行响应在写入与队列完成前绑定

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0395 | 后续查询/取消响应先重验再写入；收集请求/运行/产物来源绑定后才向队列返回完成证据 | codex | completed | L2_capability_slice | readiness/TASK-0395.md；TEST-0996 / INIT-0502；1088 passed，192项本次新专项，12项外部集成deselected，0失败/跳过，pytest耗时2.28s；合成生命周期响应/纯内存假数据库/外部SQLite；独立响应接纳边界，无真实执行或晋升 |


## TASK-0394 派发区分提交不确定与首次状态暂不可知

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0394 | 提交后查询失败保留已知run；不确定提交保留队列占用，仅明确未提交拒绝可释放 | codex | completed | L2_capability_slice | readiness/TASK-0394.md；TEST-0995 / INIT-0501；894 passed，66项本次新专项，12项外部集成deselected，0失败/跳过，pytest耗时2.25s；当前源码/合成runner/纯内存假数据库/外部临时队列验收；独立提交语义边界，无真实执行/提交或晋升 |


## TASK-0393 超时恢复核对运行身份并保留完成证据门

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0393 | 复用运行状态身份检查，超时恢复只确认失败/取消；完成交回原带计划证据门，并输出明确未决报告 | codex | completed | L2_capability_slice | readiness/TASK-0393.md；TEST-0994 / INIT-0500；794 passed，57项新专项/6项旧源码匹配非完成响应及队列对照（仅排除明确时间戳），12项外部集成deselected，0失败/跳过，pytest耗时2.05s；仅合成/假派发/外部临时队列；独立终态行为边界，无真实执行/提交或晋升 |


## TASK-0392 队列派发回执及运行状态的身份核对

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0392 | 核对派发返回的任务/引擎/配置和轮询run身份；不确定返回保留claim，拒绝错运行释放依赖，支持原本地恢复 | codex | completed | L2_capability_slice | readiness/TASK-0392.md；TEST-0993 / INIT-0499；735 passed，54项新专项/4项旧源码响应和队列对照（仅排除明确时间戳），12项外部集成deselected，0失败/跳过，pytest耗时1.90s；仅合成返回/假运行器/外部临时队列；独立返回契约修复，无真实执行/提交或晋升 |


## TASK-0391 本地严格派发器复用当前操作授权与资源检查

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0391 | 复用既有本地授权门，让严格内存派发器解析当前runner.dispatch票据，检查完整范围/预算并在假提交前重验 | codex | completed | L2_capability_slice | readiness/TASK-0391.md；TEST-0992 / INIT-0498；最终359 passed，49新项/8旧源码完整对照；静态/格式/编译、契约/文本/diff及旧改动保护通过；仅合成授权/假运行器工程，无真实执行/提交，整体开放 |


## TASK-0390 新一轮候选与显式历史队列任务的身份重叠筛查

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0390 | 重验当前和历史排名及不可变队列规格，按完整声明身份和显式状态筛查保留提案，返回匹配证据且不修改队列 | codex | completed | L2_capability_slice | readiness/TASK-0390.md；TEST-0991 / INIT-0497；最终224 passed，44新项/3旧源码完整对照；静态/格式/编译、契约/文本/diff和旧改动保护通过；仅指定历史集只读工程筛查，无全队列或并发唯一/真实执行/提交，整体开放 |


## TASK-0389 已入队候选逐状态进度与恢复动作的只读检查

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0389 | 固定入队请求重验原来源及整组规格，一次队列快照描述状态/依赖/失败和接续动作，不修改或派发任务 | codex | completed | L2_capability_slice | readiness/TASK-0389.md；TEST-0990 / INIT-0496；最终296 passed，42新项/3旧源码完整对照；触及静态/格式/编译、契约/文本/diff和旧改动保护通过；仅合成工程，无真实执行/提交，整体开放 |


## TASK-0388 候选排序显式排除冻结数据集的已知标签键

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0388 | 显式精确组合键排除冻结已知标签，保留完整分数/匹配原行证据，原排名/恢复/队列仅接剩余候选 | codex | completed | L2_capability_slice | readiness/TASK-0388.md；TEST-0989 / INIT-0495；最终997 passed，49新项/4旧源码完整对照；触及静态/格式/编译、契约/文本/diff及旧改动保护通过；仅合成工程，无真实训练执行/提交，整体开放 |


## TASK-0387 已固定下一轮准备连接转存预测评估与排序

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0387 | 重验固定下一轮准备，自动派生预测评估上下文并输出原排序可消费请求；拒绝错配与来源漂移，可重放 | codex | completed | L2_capability_slice | readiness/TASK-0387.md；TEST-0988 / INIT-0494；最终442 passed，55新项/4旧源码完整对照；触及静态/格式/编译、契约/文本/diff及旧改动保护通过；仅合成本地工程，无真实训练执行/提交，整体开放 |


## TASK-0386 已完成收集来源直接驱动标签更新与下一轮计划

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0386 | 写入前重验收集回执/完成队列，自动派生标签更新计划；复用独占发布并在写后核验实际反馈，失败可重试 | codex | completed | L2_capability_slice | readiness/TASK-0386.md；TEST-0987 / INIT-0493；最终325 passed，40新项/3旧源码完整对照；触及静态/格式/编译、契约/文本/diff和旧改动保护通过；仅合成工程，无真实执行/提交，整体开放 |

## TASK-0385 已发布状态连接完成任务的收集来源

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0385 | 只读恢复发布清单、重验来源及当前队列完成/产物范围，派生固定输入收集上下文并沿原解析/标签保留发布来源 | codex | completed | L2_capability_slice | readiness/TASK-0385.md；TEST-0986 / INIT-0492；最终1026 passed，60新项/6旧源码对照；静态/编译/契约/文本/diff和旧改动保护通过；仅合成工程，无执行/提交，整体开放 |

## TASK-0384 已入队状态任务的固定输入本地发布

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0384 | 重验原计划和已入队整组规格，按选定状态固定回执复用日常发布，保存队列到输入对应并支持中断恢复 | codex | completed | L2_capability_slice | readiness/TASK-0384.md；TEST-0985 / INIT-0491；最终287 passed，含50新项，触及静态/编译、契约/文本/diff及旧改动保护通过；合成本地发布，无执行/提交，整体开放 |

## TASK-0383 已固定逐状态计划的本地可恢复入队

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0383 | 重验固定计划并整组保存原core逐状态任务，显式总预算、仅入队内部许可/证据、冲突保护与部分完成恢复 | codex | completed | L2_capability_slice | readiness/TASK-0383.md；TEST-0984 / INIT-0490；最终535 passed，含40新项，触及静态/编译、契约/文本/diff及旧改动保护通过；仅工程本地入队，无真实执行/提交，整体开放 |

## TASK-0382 逐状态计划输入与收集反馈的精确对应

| Task ID | Objective | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0382 | 完成逐状态任务固定输入与已重验收集来源精确对应，同反应拒绝混计划及弱反馈绕过，旧任务回执保持 | codex | completed | L2_capability_slice | readiness/TASK-0382.md；TEST-0983 / INIT-0489；最终736 passed/12外部后端集成deselected，35新项与3旧源码对照；触及静态/编译、契约/保护通过，包级既有静态问题保持；无真实执行/提交，整体开放 |

## TASK-0381 已准备候选的逐状态队列任务编译

| Task | Objective | Owner | Status | Level | Evidence |
|---|---|---|---|---|---|
| TASK-0381 | 重验排名/队列/全部准备输入，按显式状态身份和逐项及总预算生成稳定core队列任务规格，完整JSON重放拒绝漂移 | codex | completed | L2_capability_slice | readiness/TASK-0381.md；TEST-0982 / INIT-0488；最终727 passed/12外部集成deselected、85新项；触及静态/编译/契约及保护通过，包级既有静态问题保留；仅任务编译，无真实入队/派发/提交，整体开放 |

## TASK-0380 收集能量显式绑定已准备输入

| Task | Objective | Owner | Status | Level | Evidence |
|---|---|---|---|---|---|
| TASK-0380 | 收集请求可显式绑定固定日常输入回执，核对结构/方法/四输入实际字节并沿恢复、标签和反馈保留来源 | codex | completed | L2_capability_slice | readiness/TASK-0380.md；TEST-0981 / INIT-0487；最终相关478 passed，39新项/3原源码对照；7文件静态/编译、契约/文本/diff及旧修改保护；仅工程输入内容绑定，无真实执行/提交，整体开放 |

## TASK-0379 日常显式输入回执的本地发布和恢复

| Task | Objective | Owner | Status | Level | Evidence |
|---|---|---|---|---|---|
| TASK-0379 | 按固定日常回执原字节发布项目内输入，核对调用者本地赝势组件/组合摘要，同内容复用并支持中断重试 | codex | completed | L2_capability_slice | readiness/TASK-0379.md；TEST-0980 / INIT-0486；最终相关284 passed，新增74项；3文件静态/编译、契约/文本/diff和旧改动保护；仅合成本地物化工程验证，无派发/真实计算/提交，整体开放 |

## TASK-0378 已入队排名候选的逐结构日常输入准备

| Task | Objective | Owner | Status | Level | Evidence |
|---|---|---|---|---|---|
| TASK-0378 | 重验保存排名和当前队列，按显式身份列完整绑定各结构输入并复用日常渲染，产生可重放的内存准备结果 | codex | completed | L2_capability_slice | readiness/TASK-0378.md；TEST-0979 / INIT-0485；相关437 passed，新增40项；3文件静态/编译、契约/文本/diff及旧改动保护；仅显式结构映射工程验证，无物化/派发/提交，整体开放 |


## TASK-0377 显式结构的日常内存输入渲染与恢复

| Task | Objective | Owner | Status | Level | Evidence |
|---|---|---|---|---|---|
| TASK-0377 | 复用原VASP渲染规则，让显式结构/固定标志/方法/参数在日常模式生成可重验的内存输入；保留受控路径 | codex | completed | L2_capability_slice | readiness/TASK-0377.md；TEST-0978 / INIT-0484；相关306 passed，58新项/6原源码回执与schema对照；5文件静态/编译、契约/文本/diff与保护检查；纯工程验证，无提交，整体开放 |


## TASK-0376 日常 VASP 输入的独占发布与中断恢复

| Task | Scope | Owner | Status | Level | Notes |
|---|---|---|---|---|---|
| TASK-0376 | 复用现有输入编译，消除检查后截断的并发窗口，冲突先拒绝、完整同内容复用，部分发布后安全重试 | codex | completed | L2_capability_slice | readiness/TASK-0376.md；TEST-0977 / INIT-0483；相关353 passed，45新发布项/4旧源码字节及handoff对照；4文件静态/编译、契约/文本/diff通过；仅合成本地工程验证，无提交，整体开放 |

## TASK-0375 收集结果的输入输出元素分组一致性

| Task | Scope | Owner | Status | Level | Notes |
|---|---|---|---|---|---|
| TASK-0375 | 收集解析比较POSCAR/CONTCAR显式元素分组及每组数量，拒绝同原子数错误合金进入能量标签和下一轮反馈 | codex | completed | L2_capability_slice | readiness/TASK-0375.md；TEST-0976 / INIT-0482；最终相关352 passed，含新结构24项/反馈4项及旧源码对照3项；3文件静态/编译、契约/文本/diff通过；工程验证，无真实执行/科学参数变化/提交，整体开放 |

## TASK-0374 日常候选排名接入本地队列与恢复证据

| Task | Scope | Owner | Status | Level | Notes |
|---|---|---|---|---|---|
| TASK-0374 | 重验排名原请求/来源，按保存摘要选择一个候选写入项目本地SQLite队列；自动保存仅入队内部授权和恢复证据 | codex | completed | L2_capability_slice | readiness/TASK-0374.md；TEST-0975 / INIT-0481；最终直接相关446 passed，含新入口50项；4文件静态/内存编译、契约/diff通过；仅本地合成工程验收，无派发/科学晋升/提交，整体目标开放 |

## TASK-0373 本地队列操作授权解析与派发前复核

| Task ID | Scope | Owner | Status | Level | Evidence / acceptance |
|---|---|---|---|---|---|
| TASK-0373 | 两个本地队列复用既有操作授权，可信解析器绑定票据身份/范围/资源；领取和标记派发前重新复核，撤销不改变任务 | codex | completed | L2_capability_slice | readiness/TASK-0373.md；TEST-0974 / INIT-0480；直接相关370 passed，5文件静态/内存编译、契约/diff通过；扩展2项历史缺日志失败保留；仅合成工程验证，无真实派发、MCP写入口或提交 |

## TASK-0372 冻结留出数据逐行区间覆盖率与恢复

| Task ID | Scope | Owner | Status | Level | Evidence / acceptance |
|---|---|---|---|---|---|
| TASK-0372 | 显式区间规格绑定逐行预测，按冻结标签重算覆盖率/宽度并恢复，可接原校准/预览/排名 | codex | completed | L2_capability_slice | readiness/TASK-0372.md；TEST-0973 / INIT-0479；最终相关809 passed，区间77项；5文件静态/内存编译、契约/diff通过，v1原源码对照保持；仅工程验证，未提交 |

## TASK-0371 外部校准证据的适用域与恢复检查

| Task ID | Scope | Owner | Status | Level | Evidence / acceptance |
|---|---|---|---|---|---|
| TASK-0371 | 缺校准证据不得通过；显式分类概率误差/回归区间覆盖率、数据范围与容差，恢复重算 | codex | completed | L2_capability_slice | readiness/TASK-0371.md；TEST-0972 / INIT-0478；最终全部 ML tests 593 passed，含95新项；4文件静态/内存编译、契约/diff通过；仅工程证据，未提交 |

## TASK-0370 外部泛化检查的指标方向与数值证据

| Task ID | Scope | Owner | Status | Level | Evidence / acceptance |
|---|---|---|---|---|---|
| TASK-0370 | 显式指标方向计算相对退化；缺对照、非法/非有限/零基准与溢出不得通过，保留既有阈值 | codex | completed | L2_capability_slice | readiness/TASK-0370.md；TEST-0971 / INIT-0477；专项 90 passed，全部 ML tests 498 passed，含 67 新项；3 文件静态/内存编译、契约/diff 通过；仅工程验证，无真实训练或提交 |

## TASK-0369 收集反馈计划消费更新快照与下一轮训练准备

| Task ID | Scope | Owner | Status | Level | Evidence / acceptance |
|---|---|---|---|---|---|
| TASK-0369 | 重派生并验证已保存反馈计划，从更新快照准备下一轮输入及显式预算，不要求未产生指标 | codex | completed | L2_capability_slice | readiness/TASK-0369.md；TEST-0970 / INIT-0476；最终 918 passed，含 51 新项；6 文件静态/内存编译、契约/diff 通过；工程验证，整体目标开放，未提交 |

## TASK-0368 多状态收集产物连接标签反馈

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0368 | 重验收集能量/标签与新增数据行，逐状态连接完成任务和原始产物，生成稳定下一轮计划 | codex | completed | L2_capability_slice | readiness/TASK-0368.md；TEST-0969 / INIT-0475；多状态原产物与重算标签反馈已验收；最终 867 passed，含 69 新项；7 文件静态/编译、契约/diff 通过；仅工程验证，未提交 |

## TASK-0367 候选身份角色绑定接回电化学反馈

| Task ID | Title | Owner | Status | Level | Notes |
|---|---|---|---|---|---|
| TASK-0367 | 导入时显式绑定反应/结构身份列，完成候选按角色精确接回已验证标签及下一轮计划 | codex | completed | L2_capability_slice | readiness/TASK-0367.md；TEST-0968 / INIT-0474；独立候选文件到队列完成与标签反馈已验收；最终 617 passed，含 65 新项；7 文件静态/编译、契约/diff 通过；仅工程验证，未提交 |


## TASK-0366 已转存候选预测与候选池连接

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0366 | 从核验文件导入完整候选预测/评分/标准差，精确连接候选池与原评估模型，接入排序恢复和队列来源；新增读取全部先查项目范围 | codex | completed | L2_capability_slice | readiness/TASK-0366.md；TEST-0967 / INIT-0473；最终相关 509 passed in 19.96s，含 114 新项；7 文件静态/内存编译、契约/diff 通过；无模型执行或提交 |

## TASK-0365 已转存逐行预测的只读评估与恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0365 | 冻结留出行与预测精确连接、显式误差重算、数据/配方/模型/运行绑定，完整恢复接原预览/排序及项目范围只读工具 | codex | completed | L2_capability_slice | readiness/TASK-0365.md；TEST-0966 / INIT-0472；最终相关回归 395 passed in 18.44s，7 文件静态/内存编译、仓库契约/diff 通过；仅合成文件/源码进程，无模型执行、训练或提交 |

## TASK-0364 电化学结构分组逐成员隔离

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0364 | 修复显式结构引用列表分组按整段 JSON 比较而漏检共享成员；复用已验证标签来源逐结构隔离，冻结/恢复/训练评估预览/增量共用校验，不自动选择分区或扩充 group_columns | codex | completed | L2_capability_slice | readiness/TASK-0364.md；TEST-0965 / INIT-0471；12 项 RED，最终明确文件 350 passed，含 29 新专项；2 文件静态/内存编译、契约/diff 通过；仅合成文件与工程预览，无训练/真实运行，未提交 |

## TASK-0363 收集产物的真实哈希与大小清单

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0363 | 修复 SSH/Slurm 收集产物大小固定为零；一次有界读取生成版本化哈希/大小清单，严格解析并连接已有 VASP 标签绑定，命令授权与收集资源上限显式检查 | codex | completed | L2_capability_slice | readiness/TASK-0363.md；TEST-0964 / INIT-0470；专项 99 passed，最终明确文件回归 348 passed，4 文件静态/内存编译、仓库契约/diff 通过；仅合成文件/假执行器，新远端协议未实测，未提交 |

## TASK-0362 已转存弛豫结果的只读路径语义修复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0362 | 修复 VASP 已转存 MLIP 结果导入被 output_path 写入保护误拦；仅该已知读取入口保持原路径，读取前验证项目/目录/文件范围及无链接，写入防覆盖不变 | codex | completed | L2_capability_slice | readiness/TASK-0362.md；TEST-0963 / INIT-0469；421 passed，含 48 新专项和新源码协议；路径/结构摘要及既有写入防覆盖通过，7 文件静态/编译、契约/diff 通过；无真实模型执行、远端或提交 |

## TASK-0361 日常收集结果复核与电化学标签入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0361 | 复用已验证的结果到标签领域接口，公开项目范围内来源摘要/状态绑定/回执恢复/标签派生；全部原始结果目录与固定文件先查后读 | codex | completed | L2_capability_slice | readiness/TASK-0361.md；TEST-0962 / INIT-0468；最终相关回归 421 passed，含 72 新专项及源码 stdio 标签→ML 冻结，初次相邻导入失败由 TASK-0362 修复；静态/编译/契约/diff 通过；不安装同步、真实运行或提交 |

## TASK-0360 已收集文件到电化学标签状态的只读连接

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0360 | 复用产物清单与 v2 parser，从实际文件派生显式种类能量状态，核对 run/hash/size/结构/审核来源；完整回执重放后复用标签与数据冻结链 | codex | completed | L2_capability_slice | readiness/TASK-0360.md；TEST-0961 / INIT-0467；277 passed，含 57 新专项及新源码进程恢复、标签冻结/增量准备/恢复物化；触及静态/编译/契约/diff 通过；无真实执行或提交 |

## TASK-0359 收集输出的能量种类与同类一致性校验

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0359 | 修复 VASP 输出把 TOTEN 与 XML e0 混比/回填；显式区分自由能、无熵能和零展宽外推能，只读最终离子步并同类校验；版本化解析结果 | codex | completed | L2_capability_slice | readiness/TASK-0359.md；TEST-0960 / INIT-0466；220 passed，含 33 新语义用例；静态/编译/XML/契约/diff 通过；无真实计算或提交 |

## TASK-0358 日常标签更新准备与恢复物化入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0358 | 复用既有标签 prepare/materialize API，公开项目范围内的只读准备和显式计划哈希物化；完整 JSON 恢复、路径先查后读、故障重试与下一轮反馈连接 | codex | completed | L2_capability_slice | readiness/TASK-0358.md；TEST-0959 / INIT-0465；406 passed，含 52 新专项及源码 stdio；静态/内存编译/契约/diff 通过；未提交 |

## TASK-0357 标签增量准备与可恢复完整物化

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0357 | ML 标签更新分为只读准备/显式哈希复核后完整发布，支持既有相同结果重试恢复，拒绝父数据或目标/派生漂移；原 append 不覆盖契约保留 | codex | completed | L2_capability_slice | readiness/TASK-0357.md；TEST-0958 / INIT-0464；354 passed，含 21 项新恢复用例/新源码进程；静态/编译/契约通过；未提交 |

## TASK-0356 新标签文件完整写入后独占发布

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0356 | core 增加同目录完整暂存后独占发布 helper，为可恢复标签物化补上最终文件不部分可见的前提；已有目标不覆盖 | codex | completed | L2_capability_slice | readiness/TASK-0356.md；TEST-0957 / INIT-0463；111 passed，含 16 新故障/竞争/完整性用例；静态/内存编译/契约通过；未提交 |

## TASK-0355 完成候选反馈的日常只读 MCP 入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0355 | 项目范围先查后读；复用完整标签回执验证和既存 SQLite 同事务任务事实，拒绝自报完成，返回下一轮准备计划/哈希 | codex | completed | L2_capability_slice | readiness/TASK-0355.md；TEST-0956 / INIT-0462；聚焦回归 350 passed，含 45 项新工具与源码 stdio；静态/编译/契约通过；误选 12 个数据库集成测试失败另记；未提交 |

## TASK-0354 既存本地队列的有界只读事务快照

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0354 | 不初始化写入适配器地读取既存 SQLite 队列；显式有界任务集、单事务快照、复用原 schema/摘要/身份校验，缺库/缺任务/损坏拒绝 | codex | completed | L2_capability_slice | readiness/TASK-0354.md；TEST-0955 / INIT-0461；相关回归 108 passed，含 24 项新增只读/竞态/完整性用例；触及静态/编译/契约通过；未提交 |

## TASK-0353 完成候选反馈重新核验实际标签内容

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0353 | 修复反馈仅比文件哈希而信任回执标签元信息；ML 复用完整重冻结验证，campaign 显式注入领域校验并拒绝缺失/漂移，保留完成队列与证据绑定 | codex | completed | L2_capability_slice | readiness/TASK-0353.md；TEST-0954 / INIT-0460；四个绕过反例已拒绝，ML/反馈/队列/日常入口 259 passed、触及静态/编译/契约通过；未提交 |

## TASK-0352 日常候选排序与可重放 JSON 恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0352 | 复用既有排序/归档，完整评估请求先复核数据再派生排序；公开只读排名与 JSON 恢复入口，重派生比较来源/提案/哈希，模式与实际路由一致 | codex | completed | L2_capability_slice | readiness/TASK-0352.md；TEST-0953 / INIT-0459；233 passed（含 23 项新工具、4 项新 snapshot 用例）、源码 stdio、触及静态/编译/契约通过；未提交 |

## TASK-0351 日常 ML 只读输入与评估预览 MCP

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0351 | 复用既有输入/评估预览接入 ml-train；项目路径先于模型读取、模式与路由一致、JSON 恢复、预算/漂移拒绝；指标明确为调用方预览值 | codex | completed | L2_capability_slice | readiness/TASK-0351.md；TEST-0952 / INIT-0458；ML/数据入口/新入口/提案队列 206 passed，含 29 项新专项及源码 stdio；静态/编译/契约通过，未提交 |

## TASK-0350 日常 ML 输入与训练评估预览

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0350 | 普通模式直接消费冻结数据与显式方法/特征/分区/预算，保留受控决策与 manifest 边界；拒绝数据/模式漂移、非法指标和超预算；只派生预览，不训练 | codex | completed | L2_capability_slice | readiness/TASK-0350.md；TEST-0951 / INIT-0457；全部 ML/相关 177 passed，3 文件静态/编译/仓库契约通过；未提交 |

## TASK-0349 日常 MCP 数据集冻结与快照复核入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0349 | 将已实现的标签来源/分组校验接入 ml-data 只读 MCP：显式项目范围、完整 JSON 请求与快照恢复、文件漂移及路径拒绝；日常模式无科研审批，不训练或写文件 | codex | completed | L2_capability_slice | readiness/TASK-0349.md；TEST-0950 / INIT-0456；17 完整新专项、210 已选相关回归及静态/编译/契约通过；未同步 MCP、未提交 |

## TASK-0348 完成候选的标签增量冻结与下一轮计划

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0348 | 旧快照不变地追加已校验标签至新数据集，完成队列候选与收集证据绑定新增标签，生成下一轮准备计划；不执行训练或计算 | codex | completed | L2_capability_slice | readiness/TASK-0348.md；临时文件/合成 queue 集成和拒绝边界；ML/反馈专项与静态/契约检查 |

## TASK-0347 候选排序来源绑定与可恢复归档

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0347 | 排序消费显式评分列并校验候选，预测提案绑定数据/配方/模型预览/训练评估/来源；复用核心状态端口可恢复归档并让队列保留绑定 | codex | completed | L2_capability_slice | readiness/TASK-0347.md；排序正反例、SQLite 恢复/幂等/漂移/损坏与队列回归；工程预览，不训练 |

## TASK-0346 训练评估预览消费冻结分组并复核数据身份

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0346 | 多个结构/反应组分别隔离；训练评估预览消费冻结 group_columns，重读 CSV 比对完整 snapshot 和 split spec，拒绝分组/内容漂移并保留确定性绑定 | codex | completed | L2_capability_slice | readiness/TASK-0346.md；多列泄漏、改写/复制绕过、JSON 恢复和有效预览专项；ML 包与契约/静态检查；不训练 |

## TASK-0345 电化学标签来源校验接入数据集冻结

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0345 | 电化学标签行进入既有 CSV freeze 时核验状态/结构/来源/门禁、输入哈希和显式方法/参考策略；快照保留逐行溯源绑定；不导入其他 engine 或执行计算 | codex | completed | L2_capability_slice | readiness/TASK-0345.md；合成标签→CSV→snapshot 正反例；ML 包与电化学标签回归、静态/契约检查；无真实运行 |

## TASK-0344 ML 候选提案接入可恢复 campaign 队列

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0344 | 在 campaign 所有权边界新增 proposal 到 durable queue 的通用适配：保留候选/评分/不确定性/选择依据/证据，稳定 task identity、幂等重复绑定并对身份漂移拒绝；不依赖 ML engine 包、不 dispatch runner | codex | completed | L2_capability_slice | readiness/TASK-0344.md; TEST-0945；proposal success/invalid/drift/idempotency/SQLite restart tests; 相关 queue 回归 41 passed；Ruff/format/compile、仓库契约和 diff check；无真实计算/远端写入 |

## TASK-0343 ML 数据集显式结构/反应分组验证

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0343 | 将结构或 reaction group 作为 SplitStrategySpec 的显式配置，冻结到 DatasetSnapshot，并在数据列、特征、跨分区泄漏检查中 fail-closed；兼容旧 row_identity_columns | codex | completed | L2_capability_slice | readiness/TASK-0343.md; dataset freeze grouped success/leakage/feature-overlap tests；Ruff/format/compile、仓库契约和 diff check；无训练、真实计算、远端写入或授权消费 |

## TASK-0342 VASP 电化学 reaction edge 通用热力学标签

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0342 | 在现有 VASP 建模边界增加配置驱动的 reaction edge 热力学标签派生：显式绑定状态能量、收敛/结构身份门禁、method profile、参考态、溶剂/热化学校正、质子/电子计量、U/pH 和输入哈希；保持 engineering_validation ceiling，不连接 runner 或真实计算 | codex | completed | L2_capability_slice | readiness/TASK-0342.md; TEST-0943 / INIT-0449; 新增专项 8 passed，VASP local modeling 回归 21 passed；Ruff/format/compile、仓库契约和 diff check；无真实计算、远端写入、授权消费或 claim release |

## TASK-0341 工作台科学资格依据结构化解释

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0341 | 在现有 `result_explanation` 中增加只读、版本化的 `qualification_basis`，汇总已有资格上限、证据引用、阶段诊断和未完成核查项，并让浏览器工作台与固定 HTML 报告复用；不新增科学阈值、不执行资格判定或 claim release | codex | completed | L2_capability_slice | readiness/TASK-0341.md; TEST-0942 / INIT-0448; source-backed RED/GREEN projection/report/browser tests, 169-item workbench ops regressions, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, authorization, scientific qualification or claim-release change |

## TASK-0340 工作台统一结果边界解释

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0340 | 将现有 `result_state`、`qualification_ceiling`、阻塞/警告和下一步动作汇总为只读、版本化、可恢复的 `result_explanation`，供 project-local projection、浏览器工作台和固定 HTML 报告共同使用；未知状态保守解释，不改变科学资格、claim release 或执行 | codex | completed | L2_capability_slice | readiness/TASK-0340.md; TEST-0941 / INIT-0447; source-backed RED/GREEN projection/report/browser tests, focused ops regressions, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, authorization, scientific qualification or claim-release change |

## TASK-0339 澄清答案重规划保留表征观察上下文

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0339 | 修复自治科研计划从已持久父计划重规划时丢失原有 `observations`/表征上下文的问题；保留来源标记和父子计划边界，答案仍只补充允许的 `materials` 或澄清上下文，不创建科学决策、授权或执行 | codex | completed | L2_capability_slice | readiness/TASK-0339.md; TEST-0940 / INIT-0446; source-backed RED/GREEN campaign and MCP replan persistence tests, focused campaign/core regressions, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, authorization consumption, scientific qualification or claim-release change |

## TASK-0335 Campaign 队列结果自动回接工作台

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0335 | 为 `CampaignQueueOrchestrator` 增加可选、脱敏、版本化的 campaign queue observation sink；ops 层将完整任务快照原子重建到项目工作台，包含状态/run/evidence/blockers/next actions，观察写失败不改变队列事实 | codex | completed | L2_capability_slice | readiness/TASK-0335.md; TEST-0936 / INIT-0442; source-backed RED/GREEN campaign observation and ops projection tests, campaign/ops regressions `49 passed`, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, authorization, scientific qualification or claim-release change |

## TASK-0334 CLI 插件注册表发现和检查

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0334 | 将 `chem-compute plugin list` 接入现有 `PluginRegistry`，增加受限 `--json` inventory 和 `plugin inspect`，输出真实引擎 ID/family/契约能力及 engineering-validation 限制；保留文本兼容，不调用 runner/远端/授权 | codex | completed | L2_capability_slice | readiness/TASK-0334.md; TEST-0935 / INIT-0441; source-backed CLI RED/GREEN inventory/inspect tests, CLI regressions `25 passed, 1 skipped`, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, scientific qualification, authorization or claim-release change |

## TASK-0328 `needs_information` 转为可回答的持久化澄清请求

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0328 | 为自治科研计划从内部缺失信息代码生成确定性、可持久化的 `clarification_requests`，包含问题、答案形状、阻塞阶段和原因；保留旧 `needs_information`/`information_requests` 字符串兼容，不自动猜测或执行 | codex | completed | L2_capability_slice | readiness/TASK-0328.md; TEST-0929 / INIT-0436; source-backed RED/GREEN planner/MCP persistence and zero-tool-call tests, focused campaign/core tests, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, authorization consumption, scientific-default or claim-release change |

## TASK-0330 VASP 离子/力历史观察进入工作台

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0330 | 从现有完整 `OUTCAR` `TOTAL-FORCE` 块保留逐离子步最大力观察，绑定来源/解析身份并进入工作台与独立报告共用 figure schema；支持中途快照、空快照、重启段和新来源替换，保持观察与科学资格边界分离 | codex | completed | L2_capability_slice | readiness/TASK-0330.md; external execution design deleted after acceptance; TEST-0931 / INIT-0438; source-backed RED/GREEN VASP force-history and workbench projection tests, focused VASP/ops regressions, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, scientific-default, convergence gate, authorization or claim-release change |

## TASK-0331 本地持久 Campaign Queue 跨实例重启恢复

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0331 | 在现有 `QueueConsumerPort` 下增加受限 SQLite 持久实现，复用任务生命周期、依赖释放、重试、取消和 metrics；新实例恢复任务、依赖、运行状态、失败原因和 evidence refs；损坏 JSON、非法状态、schema drift、digest mismatch 和重复 task_id 必须 fail-closed；保持本地单用户 engineering-validation-only 边界 | codex | completed | L2_capability_slice | readiness/TASK-0331.md; external execution design deleted after acceptance; TEST-0932; source-backed RED/GREEN SQLite queue cross-instance, lifecycle, dependency, active-recovery, corruption and transaction-boundary tests; focused core/campaign queue tests `35 passed, 2 skipped`, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, shared PostgreSQL/NATS promotion, scientific qualification, authorization or claim-release change |

## TASK-0332 Campaign 本地队列重启后状态对账入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0332 | 为 `CampaignQueueOrchestrator` 增加显式 restart reconciliation 入口，读取活动任务和 runner 当前事实，安全应用已允许的终态/观察状态转换，并返回逐任务 before/after、runner state、evidence refs 和 blockers；未知 run、查询失败、缺少节点或证据必须可解释且不自动重提；保持本地 engineering-validation-only 边界 | codex | completed | L2_capability_slice | readiness/TASK-0332.md; external execution design deleted after acceptance; TEST-0933 / INIT-0439; source-backed RED/GREEN SQLite new-instance reconciliation, idempotence, unknown-run, missing-node and incomplete-evidence tests; focused campaign/core queue tests `50 passed`, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, shared production promotion, authorization, scientific qualification or claim release |

## TASK-0333 VASP AIMD 温度历史观察

| Task ID | Scope | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0333 | 从现有 `OUTCAR` 流式解析中提取明确 `T=`/`temperature T =` 温度记录，绑定来源 SHA-256 和解析版本，进入现有工作台曲线并支持中途快照、来源替换和空快照清空；保留观察与热力学/采样科学资格边界 | codex | completed | L2_capability_slice | readiness/TASK-0333.md; external execution design deleted after acceptance; TEST-0934 / INIT-0440; source-backed RED/GREEN parser, source identity, invalid/finite, snapshot replacement and workbench figure tests; focused VASP/ops tests `60 passed`, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, scientific-default, claim-release or promotion change |

## TASK-0327 缺少内部 steps 时生成可审查候选任务树

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0327 | 在科研入口没有 caller-supplied `steps` 时，将问题识别、候选路线、输入准备和科学决策门禁编译为持久化的只读 `planning_steps`；与可执行 `steps` 分离，信息不足仍 fail-closed，不猜测科学参数、不消费授权、不触发工具 | codex | completed | L2_capability_slice | readiness/TASK-0327.md; TEST-0928 / INIT-0435; source-backed RED/GREEN planner and MCP persistence regressions, focused campaign/core tests, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, authorization consumption, scientific-default or claim-release change |

## TASK-0326 TaskCenter authority chain 显式持久化入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0326 | 增加显式的本地 TaskCenter authority chain 入口，按 ResearchDecisionPackage→TaskCenter admission→StateTransition→StateExplanation→authority snapshot 顺序复用现有 CAS 写入和校验，并返回完整记录/回执供跨进程恢复；中途缺失或冲突必须 fail-closed | codex | completed | L2_capability_slice | readiness/TASK-0326.md; external execution design deleted after acceptance; focused source-backed success/restart, missing-package, intermediate-failure and CAS-conflict tests, Ruff/format/compile, repository contracts and diff check; no cross-record atomicity, compute, remote write, dispatch, authorization consumption, scientific-default or claim-release change |

## TASK-0325 TaskCenter admission 未持久化前的状态解释边界

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0325 | 将纯 TaskCenter admission 的错误 `ready_to_dispatch`/过时 persistence 提示改为 `persistence_pending`，明确调用现有 `PersistentTaskAuthority.write_task_center_admission()` 后才可进入调度判断；保留纯函数无副作用 | codex | completed | L1_repair | readiness/TASK-0325.md; external execution design deleted after acceptance; source-backed admission/state/readiness/persistent-authority/MCP regressions, Ruff/format/compile, repository contracts and diff check; no storage implementation change, compute, remote write, scheduler action, scientific-default or claim-release change |

## TASK-0324 ResearchPlanStore 持久计划内容完整性校验

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0324 | 为新写入的 project-local research plan 增加覆盖脱敏后持久内容的 SHA-256；读取、继续和列表发现时拒绝内容、回执或摘要被篡改的 v2 记录，同时保留 v1 兼容边界 | codex | completed | L1_repair | readiness/TASK-0324.md; external execution design archived after acceptance; source-backed plan/receipt tamper, missing digest, list skip and v1 compatibility regressions, research-entry focused tests, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, scientific-default or claim-release change |

## TASK-0323 campaign checkpoint 列表读取必须校验完整性

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0323 | 外部 campaign checkpoint 列表读取复用恢复路径的 envelope、SHA-256、内容和文件名身份校验；发现损坏或身份漂移时 fail-closed，不把不可恢复文件列为可用 checkpoint | codex | completed | L1_repair | readiness/TASK-0323.md; fault recovery/checkpoint contracts; source-backed tamper, invalid-envelope, identity-mismatch and healthy-list regressions, focused campaign tests, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, scientific-default or claim-release change |

## TASK-0322 结果身份漂移触发工作台过期标记

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0322 | 当同一 `calculation_id` 的分析输入身份发生变化时，将已有图形和结果标为过期并保留固定原因；后续无新输入身份的状态刷新不得清掉该标记，避免旧图被误认为当前结果 | codex | completed | L2_capability_slice | readiness/TASK-0322.md; workbench projection/result-note/report contracts; source-backed RED/GREEN identity-drift and status-refresh tests, focused ops/core tests, Ruff/format/compile, repository contracts and diff check; no compute, remote write, MCP installation/sync, scheduler action, scientific-default or claim-release change |

## TASK-0320 跨进程重建保留任务失败解释

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0320 | 将失败/暂停状态的安全阻塞、警告、下一步、资格上限和固定诊断观察写入 daily task authority，并在工作台 authority rebuild 时恢复；禁止原始日志、秘密、任意路径和不受控错误文本持久化 | codex | completed | L2_capability_slice | readiness/TASK-0320.md; daily task authority, workbench projection/result-note contracts; source-backed authority/rebuild RED/GREEN, ops/core focused regressions, Ruff/format/compile, repository contracts and diff check; no compute, remote write, MCP installation/sync, scheduler retry, authorization/scientific-default change |

## TASK-0319 科研入口失败与继续边界的统一解释

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0319 | 为阻塞、令牌失效、计划缺失、不可继续回执和最终保存失败统一返回计划身份、失败原因、阶段/分支事实、人工介入、资格上限和不可重放边界；保持现有执行与 fail-closed 语义 | codex | completed | L2_capability_slice | readiness/TASK-0319.md; campaign/workflow/scientific/gate/OSS contracts; source-backed MCP RED/GREEN, research-entry recovery/router regressions, Ruff/format/compile, repository contracts and diff check; no compute, remote write, MCP installation/sync, authorization/scientific-default change |

## TASK-0318 科研入口信息不足状态的可解释持久返回

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0318 | 为规划未执行的科研入口返回 `plan_id`、`planning_status`、执行跳过原因和可读下一步；保留 `needs_information` fail-closed、完整计划持久化与零工具调用 | codex | completed | L2_capability_slice | readiness/TASK-0318.md; archived execution design outside source (TASK-0318_EXECUTION_DESIGN.md, external evidence); TEST-0920 / INIT-0427; campaign/workflow/scientific/gate/OSS contracts; source-backed MCP RED/GREEN, focused research-entry recovery, repository contracts and diff check; no compute, remote write, MCP installation/sync, authorization/scientific-default change |

## TASK-0317 工作台真实投影连接前 fail-closed

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0317 | 移除工作台首屏内置演示投影；初次无真实投影显示 unavailable，真实旧快照断连保留并标 stale | codex | completed | L2_capability_slice | readiness/TASK-0317.md; archived execution design outside source (TASK-0317_EXECUTION_DESIGN.completed.md, SHA256 in TEST-0919); TEST-0919 / INIT-0426; architecture/data/workbench/report/OSS contracts; frontend tests, syntax/contracts, minimal no-service browser replay; no remote action, new dependency, MCP installation, schema or scientific-default change |

## TASK-0316 电子自洽过程科研图

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0316 | 成熟Oszicar电子循环适配、固定E/dE/deps图、来源/解析版本/中途观察/报告恢复 | codex | completed | L2_capability_slice | readiness/TASK-0316.md; archived execution design outside source (TASK-0316_EXECUTION_DESIGN.completed.md, SHA256 in TEST-0918); TEST-0918 / INIT-0425; engine/package/scientific/gate/OSS contracts; VASP/ops AGENTS; officialVASP/pymatgen/py4vasp; isolated-source packages/static/contracts, realoutput oracle/MCP/read-onlyremote/restart/browser; no new compute or MCP installation |

## TASK-0315 VASP收敛观察与DOS联合查看

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0315 | 已有VASP联合查看路线、OSZICAR固定科研曲线、来源/报告/恢复 | codex | completed | L2_capability_slice | readiness/TASK-0315.md; archived execution design outside source; TEST-0917; architecture/package/workflow/scientific/gate/OSS; campaign/ops AGENTS; officialpymatgen; RED/GREEN planning/projection/schema, affected packages/static/contracts, archived output source replay/restart/browser; no new compute or MCP installation |

## TASK-0314 离线报告中的交互三维结构

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0314 | 固定官方3Dmol资源、工作台/离线报告共用、便携分发与浏览器交互 | codex | completed | L2_capability_slice | readiness/TASK-0314.md; archived execution design (external); TEST-0916 / INIT-0423; architecture/data/artifact/dependency/OSS contracts; ops AGENTS; official 3Dmol/npm/py3Dmol; RED/GREEN asset/report/portable, ops suite/static/contracts, actual archived geometry/browser with network denied; no MCP installation or new compute |


## TASK-0313 已有量化输出的默认科研分析入口

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0313 | 已有VASP/Gaussian输出识别、单分析参数/歧义边界、真实输出科研图报告和恢复 | codex | completed | L2_capability_slice | readiness/TASK-0313.md; archived execution design (external); TEST-0915 / INIT-0422; architecture/workflow/scientific/gate/OSS contracts; campaign AGENTS; officialVASP/cclib; RED/GREEN classifier/planner/schema, affected packages/static/contracts, actual archived source MCP/browser/report/restart; no new compute or MCP installation |


## TASK-0312 MSD拟合诊断、单位与科研图

| Task ID | Title | Owner | Status | Level | Required reading / acceptance |
|---|---|---|---|---|---|
| TASK-0312 | 完整原始MSD的显式拟合、残差/幂指数、单位候选与科研图/报告/恢复 | codex | completed | L2_capability_slice | readiness/TASK-0312.md; archived execution design (external); TEST-0914 / INIT-0421; engine/scientific/gate/OSS contracts; MD/ops AGENTS; officialSciPy/MDAnalysis/GROMACS2025.4; full raw/strict/window/identity/directtool/fixedplots, packages/static/contracts, realXVG replay/oracle/browser/report/restart; no new remote compute or science promotion |

## TASK-0311 真实轨迹 MSD 自动分析与科研图

| task_id | scope | owner | status | level | reading / acceptance |
|---|---|---|---|---|---|
| TASK-0311 | 已有轨迹MSD默认分析、显式滞后/拟合方法、来源版本与科研图/报告/恢复 | codex | completed | L2_capability_slice | readiness/TASK-0311.md; archived execution design (external); TEST-0912 checkpoint / TEST-0913 / INIT-0420 completed; remote2025.4 workflow/collection/restart verified; engine/workflow/scientific/gate/OSS/real-compute contracts; MD/campaign/ops AGENTS; official2025+ msd and2022.2 defects; domain/planner/engine/schema/identity/notes, packages/static/contracts, real source MSD + independent coordinate oracle + browser/report/restart |


## TASK-0310 采样资格不再由帧数与重复数代替

| task_id | scope | owner | status | level | reading / acceptance |
|---|---|---|---|---|---|
| TASK-0310 | 修复计数即采样PASS、非有限/有损转换与真实证据等级错误，保留日常分析 | codex | completed | L2_capability_slice | readiness/TASK-0310.md; archived execution design (external); TEST-0911 / INIT-0418; engine/scientific/gate/OSS contracts, MD AGENTS, PyMBAR assumptions; qualification boundary/domain/daily workflow tests; MD package/static/contracts; no remote side effects |


## TASK-0309 已有 GROMACS 能量输出的自动分析入口

| task_id | scope | owner | status | level | reading / acceptance |
|---|---|---|---|---|---|
| TASK-0309 | 科研请求自动选择已有EDR能量分析，复用统计/科研图/缓存，不要求新模拟TPR | codex | completed | L2_capability_slice | readiness/TASK-0309.md; archived execution design (external); TEST-0910 / INIT-0417; package/workflow/scientific/OSS/real-compute contracts; campaign AGENTS; GROMACS2022.2 energy; normalization/planner/router regressions, campaign package/static/contracts, isolated source real energy and restart |


## TASK-0308 能量时间序列的实际采样诊断

| task_id | scope | owner | status | level | reading / acceptance |
|---|---|---|---|---|---|
| TASK-0308 | 已验证完整XVG能量序列的相关性、有效样本与分块误差，自动进入既有科研图/报告 | codex | completed | L2_capability_slice | readiness/TASK-0308.md; TEST-0909 / INIT-0416; archived execution design (external); engine/scientific/data/gate/dependency/OSS contracts; MD/ops AGENTS; PyMBAR timeseries; source/domain/router/projection tests; actual-output replay/browser; affected packages/static/contracts |


- 验收:959相关测试通过/2服务跳过/3集成未选, 末次22回归/32前端; 真实11点energy/新进程防重、数值oracle/浏览器误差棒、报告数据/静态/契约/锁通过。未评科学资格; 默认energy选路和数量资格问题另批。设计外存删除, 无模拟/MCP安装注册, 总目标开放。

## TASK-0307 分析输入来源绑定

| task_id | scope | owner | status | level | reading / acceptance |
|---|---|---|---|---|---|
| TASK-0307 | GROMACS分析实际输入前后核验，绑定参数及输出，持久化版本并在工作台查看 | codex | completed | L2_capability_slice | readiness/TASK-0307.md; TEST-0908 / INIT-0415; archived execution design (external); artifact/data/gate/authorization/OSS contracts; MD/core/ops AGENTS; GNU coreutils; shell/engine/project/authority/projection tests; source MCP live GROMACS; frontend/static/contracts |

- 验收：独立源码940相关包通过/2服务跳过/3集成未选；末次156回归、31前端、真实GROMACS/9远端Shell场景、浏览器及新进程防重通过；静态/契约通过。两次读取核验不提供不可变快照/作业归属/科学资格；无新模拟或MCP安装注册。登记后设计外存删除，总目标开放。


## TASK-0306 真实轨迹的归一化径向分布分析

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0306 | 复用集群GROMACS从实际轨迹生成归一化RDF，贯通科研计划、项目回收和既有科研图 | codex | completed | L2_capability_slice | readiness/TASK-0306.md; TEST-0907 / INIT-0414; archived execution design (external); engine/scientific/data/gate/authorization/OSS contracts; MD/campaign/ops AGENTS; GROMACS official RDF; engine/project/research/XVG/figure tests; isolated backend source MCP smoke/browser; affected packages/static/contracts |

- 验收：已有轨迹只生成一次分析；1162源测试、最后100直接回归、30前端及实际GROMACS/55点归一化独立核对/浏览器/新进程防重通过。2项服务验收跳过、23项外部集成未选；不计为通过。仅三维原子组RDF单XVG，统计资格、完整输入来源绑定与通用MD仍开放；无新模拟或MCP安装注册。登记后设计外存删除。

## TASK-0305 Gaussian优化判据的中途观察与科研曲线

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0305 | 从当前日志段提取实际几何判据/阈值/YES-NO，增量展示归一化收敛曲线与结果说明 | codex | completed | L2_capability_slice | readiness/TASK-0305.md; TEST-0906 / INIT-0413; archived execution design (external); engine/scientific/gate/data/OSS contracts; Gaussian/ops AGENTS; parser/notes/projection/current-scope tests; real archived source MCP replay and browser; affected packages/static/contracts |

- 验收：独立源码707通过、5项其他服务验收未配置而跳过；30项前端通过；真实H2日志6个独立源码MCP进程回放，3组完整表与cclib数组完全一致；浏览器首点/增量/缺项/新任务清空及静态/契约通过。固定离线报告生成与数据验证通过，独立文件浏览器预览受协议限制未验证。仅观察判据，不新增科学阈值或资格晋升；无新计算/依赖/MCP安装注册。登记后临时设计外存删除，整体目标开放。

## TASK-0304 Gaussian多段日志的当前结果隔离

| task_id | scope | owner | status | level | reading / acceptance |
|---|---|---|---|---|---|
| TASK-0304 | 当前结束、能量、频率、方法、家族证据与结构绑定同一日志分段，保留历史摘要 | codex | completed | L2_capability_slice | readiness/TASK-0304.md; TEST-0905 / INIT-0412; archived execution design (external); architecture/engine/scientific/gate/OSS contracts; Gaussian AGENTS; text/file/fixture/bridge tests; real archived OptFreq replay; package/static/contracts |

- 验收：独立源码264项通过、真实归档日志3个独立源码MCP进程回放、静态/AST/契约通过。当前段结束/能量/频率/结构不借用旧段；此前优化保留历史摘要。无新计算、依赖或MCP安装注册；科学及全程序目标开放，临时设计登记后外存删除。

## TASK-0303 Gaussian续算记录的明确位置和失败保护

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0303 | 独立声明本机/远端保存位置，提交前检查路径，记录失败保留已提交作业及补写信息 | codex | completed | L2_capability_slice | readiness/TASK-0303.md; TEST-0904 / INIT-0411; archived execution design (external); architecture/artifact/authorization/gate/OSS contracts; core AGENTS; Gaussian/security/ledger tests; isolated live remote ledger smoke; static/contracts |


- 验收：独立源码三个完整文件163通过，真实SSH9次补写/3条记录及末次重放无重复，静态/契约通过；原28项最后的记录缺陷关闭。仅记录IO，无科学作业或晋升；整体目标开放。临时设计登记后外存删除。


## TASK-0302 运行中能量和结构进入工作台

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0302 | 运行中状态查询有界读取VASP/Gaussian已写出结果，复用解析与图形，保留运行状态及临时观察边界 | codex | completed | L2_capability_slice | readiness/TASK-0302.md; TEST-0903 / INIT-0410; archived execution design (external); artifact/data/gate/authorization/OSS contracts; ops AGENTS; status/identity/transport/projection regressions; source MCP live observation and browser; affected ops/static/contracts |

- 验收：604包级/关联通过、5专用服务配置跳过；最终独立提交源码102针对性及30前端通过；真实Slurm43776分阶段归档/开发夹具回放、跨进程中途观察及终态分析、浏览器/报告/静态/契约通过。另一次宽选195通过/28失败后中止，28项在原HEAD逐项同样失败；不宣称全套GREEN。登记后外存并删除临时设计，总目标仍开放。


## TASK-0301 真实结构进入交互式工作台

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0301 | Gaussian 初始模型及 Gaussian/VASP 输出结构进入现有查看器，绑定真实字节和计算版本，可切换并回溯 | codex | completed | L2_capability_slice | readiness/TASK-0301.md; architecture/artifact/data/OSS contracts; ops/Gaussian AGENTS; projection/molecular/parser/identity regressions; real archived-output replay and browser; affected packages/static/contracts |


- 验收：TEST-0902 / INIT-0409；678包级/关联通过、16同HEAD既有失败及5专用服务配置跳过；最终92针对性、27前端通过，真实43775归档源码MCP/独立坐标、周期夹具及浏览器/静态/契约核查。科学/全程序目标开放，执行设计登记后删除。


## TASK-0300 分子结构直接准备 Gaussian 计算

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0300 | 将分子来源与显式科学设置接入项目准备及科研自动任务链，独占上传和回读，保留已有输入路径 | codex | completed | L2_capability_slice | readiness/TASK-0300.md; architecture/package/workflow/scientific/gate/OSS/authorization contracts; Gaussian/campaign AGENTS; focused molecule/remote staging/auto-plan tests; bounded source MCP live prepare and existing execution chain; affected suites/static/contracts |


- 验收：TEST-0901；546项包级/关联通过，最后route补丁后24项分子回归；源码MCP43775从SMILES建模到跨进程收回/分析及工作台/报告，完成后重复请求不重投。两次早期失败保留，内存格式及预检身份已修复。科学/全程序目标开放，临时设计登记后删除。

## TASK-0299 分子初始结构生成与优化可靠性

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0299 | 修复格式/参数忽略、优化丢失原几何及失败伪造能量，保留拓扑并如实选择收敛构象 | codex | completed | L2_capability_slice | readiness/TASK-0299.md; scientific/validation/security/OSS contracts; RDKit official docs; real library regressions and source MCP smoke; touched static/contracts |

- 验收：TEST-0900；22项核心回归通过；较广检查62通过/5失败，缺Packmol补齐后对应1项通过，剩余4项在独立HEAD同样失败并定位。仓库外6次源码MCP调用、独立力场几何/能量及静态/契约核对通过。仅初始结构可靠性，自动Gaussian输入衔接和总目标仍开放；临时设计登记后删除。

## TASK-0298 Gaussian实际计算条件与热化学观察

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0298 | 统一日志元数据与热化学提取，接通日常分析及工作台/报告的实际方法、条件和缺项说明 | codex | completed | L2_capability_slice | readiness/TASK-0298.md; scientific/data/OSS contracts; Gaussian/ops AGENTS; shared parser and daily/notes tests; real archived SP/opt-freq replay with oracle/browser; package/static/contracts |

- 验收：TEST-0899；645项通过/5专用服务配置跳过，17历史断言在独立HEAD源码同样失败并保留。真实SP/opt-freq归档日志与cclib、工作台/报告核对，触及静态/契约通过；科学及总目标开放。临时设计登记后删除。

## TASK-0297 独立量化子任务的配置与资源等待

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0297 | 科研入口按输入独立配置量化子任务，验证目录/目标边界，限制计划内并发并持久续接 | codex | completed | L2_capability_slice | readiness/TASK-0297.md; workflow/scientific/authorization/OSS contracts; campaign AGENTS; per-input schema/negative/continuation tests; bounded source Gaussian batch; campaign/static/contracts |

- 验收：TEST-0898；包级与关联414项通过，两个真实Gaussian作业43772/43773跨进程顺序执行、独立收回/解析及工作台展示，无重投。触及静态/契约通过，既有包级静态问题保持；科学及全程序目标开放。临时设计登记后删除。

## TASK-0296 科研入口的量化计算方案衔接

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0296 | 自动量化任务链按公开接口分派参数，保留已选输入/设置/环境并通过任务权威跨进程续接 | codex | completed | L2_capability_slice | readiness/TASK-0296.md; workflow/scientific/authorization/OSS contracts; campaign AGENTS; generated schema/dispatch/recovery tests; bounded source Gaussian smoke; campaign/static/contracts |

- 验收：TEST-0897；量化公开接口/分派/持久恢复、包级与关联379项通过及最终补充选择器；真实Gaussian43771跨进程回到工作台且无重投。触及静态/契约通过；科学及总目标开放。临时设计登记后删除。

## TASK-0295 同一科研工作台切换多个项目

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0295 | 单一服务侧栏列出明确指定的多个项目，各项目任务/图形/报告/事件流隔离，异常不回退其他项目 | codex | completed | L2_capability_slice | readiness/TASK-0295.md; data/workflow/OSS contracts; ops AGENTS; runtime/frontend/report/portable tests; multi-project actual-file replay and browser; ops package/static/contracts |

- 验收：TEST-0896；ops434+便携4通过/5项独立服务配置跳过，前端25通过；三个既有真实输出本地重放及浏览器切换/故障/恢复/报告/URL核查通过。未安装注册MCP、远端执行或晋升科学资格；总目标开放。临时设计在登记后删除。

## TASK-0294 输出文件与解析结果绑定

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0294 | 本次收集输出、解析结果和计算身份贯通，拒绝残留文件与哈希变化进入图形 | codex | completed | L2_capability_slice | readiness/TASK-0294.md; artifact/data/security/OSS contracts; task/engine/projection/report/Node regressions; real local replay; affected packages and static/contracts |

- 验收：TEST-0895；672 passed / 5 isolated-service profile skips，Node20；三个真实归档输出本地重放、614行图形导出、网页及固定报告来源核对通过。仅确认解析字节一致，不证明作业生成关系、科学资格或全程序完成。未安装注册项目MCP。临时执行设计已在验收登记后删除。

## TASK-0293 计算身份与历史结果隔离

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0293 | 同一作业查询分析保持稳定身份，新运行的旧结果明确标为历史并防止图形混接 | codex | completed | L2_capability_slice | readiness/TASK-0293.md; data/artifact/workflow/security/OSS contracts; task authority and ops/frontend/report tests; source-backed current artifact replay and browser; touched static/contracts |

- 验收：TEST-0894；663 passed / 5 isolated-service profile skips，Node 19 passed；真实 XVG 的 11 点本地重放、网页与离线报告历史筛选、并发事件及重建通过。身份只覆盖已登记输入与设置，不证明输入输出匹配或科学资格。未安装注册项目 MCP。

## TASK-0292 VASP与Gaussian作业状态和失败说明

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0292 | 从既有监控封装提取真实调度状态，安全读取已失败任务日志并在工作台统一解释 | codex | completed | L2_capability_slice | readiness/TASK-0292.md; engine/scientific/security/authorization/OSS contracts; focused status/facade/diagnosis/projection; source-backed existing remote observations; ops package and static/contracts |

## TASK-0291 失败作业诊断与工作台状态

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0291 | 区分查询与作业状态，自动有界读取失败 MD 日志并提供可追溯症状及安全下一步 | codex | completed | L2_capability_slice | readiness/TASK-0291.md; engine/data/security/authorization/OSS contracts; MD/ops AGENTS; focused log/status/router/projection; MD/ops packages; existing remote failure read-only smoke; static/contracts |

## TASK-0290 多子任务失败隔离与资源等待

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0290 | 保留失败原因并停止失败数据后继，继续独立计算，仅在确认终止后复用资源并持久续接 | codex | completed | L2_capability_slice | readiness/TASK-0290.md; workflow/scientific/authorization/OSS contracts; campaign AGENTS; focused graph/router/recovery; isolated real mixed-outcome GROMACS; campaign package and static/contracts |

## TASK-0289 多个已准备 MD 输入自动编排

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0289 | 从多个独立子目录中的已准备 GROMACS 输入自动安排子任务、限制并发并持久续接逐项结果 | codex | completed | L2_capability_slice | readiness/TASK-0289.md; workflow/scientific/authorization/OSS contracts; campaign AGENTS; focused planner/router/store regressions; isolated real multi-input GROMACS; campaign package and static/contracts |

## TASK-0288 可离线核对的阶段结果报告

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0288 | 将当前真实投影保存为固定的离线科研报告，复用既有图形并提供精确数据与来源，保留证据用途边界 | codex | completed | L2_capability_slice | readiness/TASK-0288.md; TEST-0889; data/artifact/CLI/OSS contracts; ops/CLI AGENTS; focused report/runtime/CLI and affected package tests; actual MD snapshot/browser; static/contracts |

## TASK-0287 已准备 GROMACS 输入接入科研问题入口

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0287 | 复用日常准备与持久阶段推进，自动执行已准备 MD 输入并回收/分析，不要求用户手写工具步骤 | codex | completed | L2_capability_slice | readiness/TASK-0287.md; TEST-0888; workflow/scientific/authorization/OSS contracts; campaign AGENTS; campaign/MD/router/recovery tests; isolated real GROMACS entry/continue; static/contracts |

## TASK-0286 VASP 态密度输出接入科研工作台

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0286 | 复用成熟 XML 解析，将真实 DOS/PDOS 按参考、单位、自旋和来源接入项目分析及已有曲线 | codex | completed | L2_capability_slice | readiness/TASK-0286.md; TEST-0887; engine/data/scientific contracts; VASP/ops package tests; router/catalog/parser/projection/browser; static/contracts |

## TASK-0285 结果证据与用途边界可读化

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0285 | 分开显示操作进度、已观察事实和待核查事项，保留来源且按任务筛选，避免内部诊断重复堆积 | codex | completed | L2_capability_slice | readiness/TASK-0285.md; TEST-0886; docs/12_VALIDATION_AND_GATE_CONTRACT.md; ops AGENTS; workbench projection/scope/result-note regressions; ops package/Node/browser/static/contracts/diff |

## TASK-0284 科研工作台随便携程序交付

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0284 | 将现有科研网页与只读启动入口加入同一便携快照，哈希覆盖且不带真实项目数据 | codex | completed | L2_capability_slice | readiness/TASK-0284.md; TEST-0885; existing portable installer/launcher and workbench runtime; TASK-0264/0283 evidence; isolated copy/dispatch tests; static/compile/contracts/diff |

## TASK-0283 真实 MD 曲线进入科研工作台

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0283 | 将核实哈希的真实 GROMACS XVG 与轴/图例交给已有工作台科研曲线，支持任务归属与增量替换 | codex | completed | L2_capability_slice | readiness/TASK-0283.md; TEST-0883; docs/09_DATA_PLATFORM_CONTRACT.md; docs/06_ENGINE_PLUGIN_CONTRACT.md; MD/ops package AGENTS; MD parser/workbench/router tests; actual EDR analysis and browser; static/contracts/diff |

## TASK-0282 工作台任务归属与稳定刷新

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0282 | 让侧栏任务筛选图形、结果和结构；明确未归属数据并在增量刷新时保留选择和图形交互 | codex | completed | L2_capability_slice | readiness/TASK-0282.md; TEST-0879; docs/09_DATA_PLATFORM_CONTRACT.md; projection/runtime tests; Node scope tests; browser interaction/screenshots; Ruff/compile/contracts/diff |

- scope: additive task ownership fields and reusable presentation filtering; no task execution, scientific default or qualification change.
- completion_standard: separate task results do not mix; shared figures filter at point/series level; old unbound data remains accessible; refresh retains valid selections; browser verifies actual page.

## TASK-0280 渲染审计保留虚拟环境身份

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0280 | 修复渲染审计解析 Python 软链接后丢失虚拟环境，以及不同环境共享基础 Python 时被混同的问题 | codex | completed | L2_capability_slice | readiness/TASK-0280.md; TEST-0877; existing runtime audit contract; interpreter identity regression; actual render and tamper tests; Ruff/compile/contracts/diff |

- scope: preserve executable launch path and compare environment-specific interpreter identity; existing exact package and source validation retained.
- completion_standard: manifest retains venv executable location; same base executable in different venvs is rejected before package probing; actual consensus/tamper validation no longer drops the configured environment.

## TASK-0279 Intel Mac 独立结构渲染兼容

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0279 | 为 Intel Mac 增加明确版本的 OVITO 渲染配置并验证双后端实际出图，保持默认配置与完整性检查 | codex | completed | L2_capability_slice | readiness/TASK-0279.md; TEST-0878; docs/06_ENGINE_PLUGIN_CONTRACT.md; docs/12_VALIDATION_AND_GATE_CONTRACT.md; real render tests; focused production-backend tests; lock/contracts/Ruff/compile/diff |

- dependency_gate: pass for officially distributed OVITO 3.11.3 Intel Mac wheels, PyVista 0.48.4 and VTK 9.6.2; no custom renderer or scientific engine.
- scope: explicit alternate renderer profile, profile validation/selection in existing backend, platform dependency markers and development test interpreter portability; existing 3.15.5 profile remains default.
- completion_standard: actual four-view render, repeatability, camera/coverage and three-parser consensus pass using installed dependencies; actual version appears in profile and audit, mismatched/tampered profiles remain rejected; no MCP registration or scientific qualification promotion.

## TASK-0278 VASP 旧夹具跨平台修复

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0278 | 修复提交与产品证据测试中 Windows 专用路径及遗漏的现行材料证据字段 | codex | completed | L1_repair | affected VASP tests and current source validators; focused pytest; Ruff/format/compile/diff; TASK_LOG closeout |

- scope: existing test fixtures only; no product contract, authorization check or scientific default relaxed.
- completion_standard: submission service, product evidence and NEB continuation tests exercise their intended branches on POSIX and Windows using existing safe tmp_path roots and current evidence contracts.

## TASK-0277 跨平台科学依赖安装兼容

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0277 | 修复 Intel Mac 结构依赖不可解析与晶体搜索缺少兼容运行库，同步便携锁定清单并验证实际科学库行为 | codex | completed | L2_capability_slice | readiness/TASK-0277.md; TEST-0876; docs/18_CODE_STYLE_AND_DEPENDENCY_POLICY.md; docs/23_OPEN_SOURCE_REUSE_POLICY.md; core/vasp package AGENTS.md; optional structure/search smoke; uv lock --check; portable manifest consistency; contracts/diff |

- scope: dependency metadata, reproducible workspace/portable locks, developer dependencies and installation guidance; no production source or method-default change.
- dependency_gate: pass for upstream PyPI distributions, existing lazy scientific adapters and uv workspace; no new engine or service.
- completion_standard: Intel Mac selects a verified RDKit distribution without changing the existing range on other platforms; search extra includes the runtime needed by PyXtal; portable input declarations match package metadata; structure/search behavior passes with installed libraries; no local Chem MCP installation or registration.
- boundary: platform resolution is not cross-platform scientific qualification; optional scientific stacks remain separate where incompatible.

## TASK-0276 独立材料分支在等待时继续推进

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0276 | 首个材料运行时继续推进独立分支，并持久保存和续接多个等待节点 | codex | completed | L2_capability_slice | readiness/TASK-0276.md; TEST-0875; docs/07_WORKFLOW_DAG_CONTRACT.md; campaign/research-entry regression; Ruff/compile/contracts/diff |

- scope: existing internal dependency graph and project-tool facade; additive waiting_stages receipt field.
- acceptance: independent material branches all reach monitoring; only completed branches collect/analyze; fresh-store continuation does not repeat submissions or completed analysis.
- boundary: existing operation budgets/authorization unchanged; no scheduler, thread pool, remote execution or scientific default.

## TASK-0275 协调者失效与监控回归修复

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0275 | 修复数据库领导者过期后仍可自认有效及过期心跳复活，校正监控测试并使用实际采样吞吐量 | codex | completed | L2_capability_slice | readiness/TASK-0275.md; TEST-0874; docs/14_REAL_COMPUTE_AUTHORIZATION.md; focused campaign monitoring/distributed tests; isolated PostgreSQL smoke; Ruff/compile/diff |

- scope: existing campaign coordination and monitoring; external temporary database only, no user jobs or existing database mutations.
- acceptance: expired/stolen/old-generation leader cannot authorize work or renew; database error clears cached leadership; actual interval/count throughput; current-contract monitoring fixtures pass.
- boundary: no distributed worker promotion, scheduler submission, scientific defaults, MCP installation or global configuration changes.

## TASK-0274 研究入口持久续接与防重复推进

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0274 | 修复计划/回执身份漂移、静默保存失败、重复预览丢进度与并发继续重放 | codex | completed | L2_capability_slice | readiness/TASK-0274.md; TEST-0873; docs/09_DATA_PLATFORM_CONTRACT.md; focused campaign/ops/router tests; Ruff/compile/contracts/diff |

- scope: existing campaign orchestration, project-local derived plan store, source-backed MCP entrypoints; no scientific defaults, dependency installation, remote writes or production promotion.
- acceptance: saved plan identity survives generated steps and fresh-instance continuation; persistence errors visible before dispatch; previews preserve receipts; stale/terminal/concurrent continue cannot replay execution; symlink parents refused.

## TASK-0273 科研路线预览与任务族扩展

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0273 | 将现有研究决策 route spec 接入自动科研入口，扩展常见计算任务族识别，并对尚未接通执行器的路线明确返回边界 | codex | completed | L2_capability_slice | readiness/TASK-0273.md; TEST-0873; docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md; research decision and autonomous orchestration tests; touched Ruff/compile; repository contracts; git diff --check |

- requested_change: 计划返回路线候选、模型假设、方法/参数主题、所需工具、预期产物和执行可用性；新增电子结构、声子、弹性、AIMD、光谱、TS/IRC、覆盖度、溶剂/界面和带电缺陷任务族的保守识别。
- affected_packages: `chem_compute_campaign`; source-backed campaign/router tests.
- dependency_gate: pass for existing question classifier and route specs; fail for final method/parameter decisions, production engine qualification, claim release and real compute.
- completion_standard: old explicit steps remain compatible; new route candidates are persisted; unsupported execution families never become generic submit steps.
- boundary: no background worker, scheduler, new workflow engine, MCP installation or real compute.

## TASK-0272 可扩展科研图能力与离线工作台

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0272 | 建立可查询科研图能力注册表，并在图形 CDN 不可用时使用原生 SVG 降级展示 | codex | completed | L2_capability_slice | readiness/TASK-0272.md; TEST-0880; TEST-0879; docs/09_DATA_PLATFORM_CONTRACT.md; workbench projection/runtime tests; node syntax; repository contracts; git diff --check |

- requested_change: 去除 figure_type 固定集合对扩展的阻碍；增加误差和数据状态字段；前端离线仍显示基础图形。
- affected_packages: chem_compute_ops; apps/research_workbench.
- dependency_gate: pass for current projection and loopback runtime.
- completion_standard: versioned registry endpoint, extensible projection types, SVG fallback, backward compatibility.
- boundary: no scientific qualification, claim release, remote mutation, or MCP installation.

## TASK-0271 科研问题入口与可恢复计划

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0271 | 让用户只提供科研问题、表征信息和可用资源时生成可审查计划，保存稳定计划并提供可继续入口 | codex | completed | L2_capability_slice | readiness/TASK-0271.md; TEST-0873; docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md; campaign orchestration and project MCP focused selectors; touched Ruff/compile; repository contracts; git diff --check |

- requested_change: 取消用户手写内部 steps 的要求；结构化表征线索；允许无 materials 的计划预览；对模糊问题返回可补充信息；保存可恢复计划。
- affected_packages: chem_compute_campaign; tools/mcp; chem_compute_ops.
- dependency_gate: pass for existing project facade and task authority; fail for background worker, new scheduler, scientific claim release, and real remote mutation.
- completion_standard: generated plan, structured information-needed response, stable persisted plan metadata, continuation compatibility, and preserved explicit-step behavior.
- boundary: no background service, no change to controlled authorization, no scientific qualification or claim release.

## TASK-0270 自动科研入口的阶段化执行与可恢复推进

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0270 | 将自动科研入口从仅生成 `prepare/status` 扩展为可暂停、可继续的 `prepare/submit/monitor/collect/analyze` 阶段链，并阻止运行中的任务提前进入回收和分析 | codex | completed | L2_capability_slice | `readiness/TASK-0270.md`; `docs/07_WORKFLOW_DAG_CONTRACT.md`; `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`; `docs/12_VALIDATION_AND_GATE_CONTRACT.md`; campaign orchestration and project MCP focused selectors; touched Ruff/format/compile; repository contracts; `git diff --check` |

- requested_change: 用户无需手写内部 steps；系统在现有 project facade 范围内自动生成完整的阶段化计划，运行中状态返回可继续的 receipt，不向用户暴露内部票据。
- affected_packages: `chem_compute_campaign`; `tools/mcp`; `chem_compute_ops`。
- dependency_gate: pass for existing campaign models, project facade, task authority and workbench projection; fail for background worker, shared queue, new workflow engine and claim release.
- real_compute_impact: current slice has no real compute or remote mutation; source-backed and injected lifecycle validation only.
- completion_standard: default plan contains five stages; monitor running/queued state returns waiting and resume metadata; downstream collect/analyze are not invoked; explicit plans remain compatible.
- verification: `readiness/TASK-0270.md`; focused campaign and router tests; touched static checks; repository contracts; `git diff --check`。
- boundary: this slice does not create an offline daemon, change controlled authorization, choose scientific parameters, qualify results, or promote a capability.

## TASK-0269 日常模式单输入短 MD 提交准入

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0269 | 让 `assist`/`reproducible` 模式下满足固定资源上限的单输入短 GROMACS 任务直接走已有引擎边界检查，不再要求用户逐步提供项目租约或内部票据；`controlled` 模式保持严格授权链 | codex | completed | L2_capability_slice | `readiness/TASK-0269.md`; TEST-0882; `docs/14_REAL_COMPUTE_AUTHORIZATION.md`; bounded MD/router/daily-record tests; touched static checks; repository contracts; real Slurm job 43750 |

- requested_change: 修复日常模式和当前能力登记之间的冲突；仅放行一个明确 `.tpr`、单任务、单节点、最多 16 CPU、最多 30 分钟的 GROMACS 提交，继续保留输入、目标、路径、资源和执行记录检查；不放宽批处理、数组、ML、VASP、Gaussian 或受控工作流。
- affected_packages: `tools/mcp/chem_mcp_server.py`; `tools/mcp/servers/md_engine.py`; router tests.
- dependency_gate: pass for existing `ExecutionMode`, GROMACS bounded plan and project facade; fail for new scheduler, authorization, or workflow dependencies.
- real_compute_impact: source tests use fake delegates; bounded developer live validation used the existing GROMACS/Slurm backend in an isolated namespace (8 Ar atoms, 100 steps, one CPU/node, one-minute limit; job 43750 completed in six seconds). Receipts remain outside the repository.
- completion_standard: bounded assist MD submit reaches the existing engine delegate with no lease/ticket request; invalid or oversized requests remain blocked; controlled MD submit still requires lease and internal ticket; VASP/Gaussian behavior is unchanged.
- verification: focused router regression, MD engine bounded-plan tests, touched Ruff/format/compile, repository contracts, and diff check.
- boundary: this does not promote MD scientific qualification, create a background service, enable arrays/batches, or change claim release.
- closeout: effective mode is shared by admission/authorization/records; invalid, fractional, zero, boolean and conflicting resource values are rejected before side effects. External durable records are automatic, and failed/uncertain receipts never authorize retry. Existing output collision and duplicate-submission checks retained. Actual energy output has 11 points, but its workbench curve adapter remains a separate follow-up.

## TASK-0268 项目任务权威状态与投影重建

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0268 | 将日常项目任务事件接入外部证据根下的 SQLite 权威状态，并提供可重启读取的安全任务快照，作为工作台投影和后续恢复的事实来源 | codex | completed | L2_capability_slice | `readiness/TASK-0268.md`; TEST-0881; `docs/09_DATA_PLATFORM_CONTRACT.md`; `docs/16_OBSERVABILITY_AND_OPERATIONS.md`; `docs/execution/CAPABILITY_REGISTRY.md`; focused project-task/durable-state tests; touched Ruff/format/compile; repository contracts; `git diff --check` |

- requested_change: 保留现有 JSONL/JSON 详细事件记录，同时在 `CHEM_COMPUTE_EVIDENCE_ROOT` 下写入安全、可比较版本的任务最新状态；跨进程重启后可以读取任务状态，冲突不得静默覆盖；工作台仍是派生投影，不提升科学资格。
- affected_packages: `tools/mcp`; `chem_compute_ops`; `chem_compute_core` tests。
- dependency_gate: pass for the existing `DurableStateKey`/`DurableStateWriteRequest` contract and `SqliteDurableStateStore`; fail for shared PostgreSQL/object-store migration, real compute, queue consumer promotion, or scientific claim release.
- real_compute_impact: none; tests use `tmp_path` evidence roots and no scheduler or remote connection.
- completion_standard: every saved daily task event updates one authority record keyed by project identity and task ID; payload contains only redacted status/job/input-hash fields; compare-and-set conflicts are handled without stale overwrite; latest authority state can be read after a new Python process; existing operation responses and detailed event files remain compatible; projection failures remain separate from authority failures.
- verification: focused durable-state and project-task continuation selectors; Python compile; touched Ruff/format; repository contracts; `git diff --check`.
- boundary: this slice does not create a background daemon, submit jobs, alter engine scientific defaults, or make the projection authoritative.

## TASK-0267 真实项目结果自动回接科研工作台

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0267 | 将项目操作返回的任务状态、阻塞/警告和明确结果值安全合并到项目级工作台投影，并在前端展示每步状态与有明确物理量语义的数据 | codex | completed | L2_capability_slice | `readiness/TASK-0267.md`; focused workbench projection and project-task continuation tests; touched Ruff/format/compile; JavaScript syntax; repository contracts; `git diff --check` |

- requested_change: 统一把真实 project facade 操作结果写入 `<project_root>/.chem-compute/workbench/projection.json`，支持多任务增量合并、结果来源引用、固定字段白名单、原子写入和并发保护；写入失败不能改变原操作结果。
- affected_packages: `chem_compute_ops`; `tools/mcp`; `apps/research_workbench`。
- dependency_gate: pass for existing Pydantic projection models, project facade result contract, standard-library JSON/filesystem primitives and loopback reader; no new runtime dependency.
- closure_gate: before = project operations save task events while the workbench reads a separately prepared projection; after = each operation updates the project-local read-only projection and the existing workbench service exposes the new task/result without generated page code.
- mock_dry_run_debt_gate: temporary-directory source-backed handler tests only; no real compute, scheduler mutation, scientific qualification or claim release.
- mainline_eligibility: eligible because it connects existing project operations to the current user-facing workbench and reduces the live-result closure path.
- allowed_action_mode: `implementation_allowed`。
- capability_promotion_target: `capability.ops.workbench_result_projection`; candidate/local integration evidence only, no production promotion.
- boundary: projection is non-authoritative; never store credentials, tickets, full MCP responses, raw input/output paths or infer scientific quantities. Total/SCF energies remain explicitly labelled and never become free-energy steps without free-energy evidence and reference-state provenance.
- completion_standard: prepare/status/submit/collect/analyze and blocked outcomes produce stable task/stage updates; repeated calls merge rather than overwrite sibling tasks; explicit numeric analysis values create correctly labelled point figures; corrupt or symlinked projection files are preserved and reported; frontend shows operation status and updates in the existing reusable page.
- verification: projection adapter tests, project task wrapper integration tests, Ruff/format/compile, `node --check apps/research_workbench/app.js`, `tools/verify_repo_contracts.py`, and `git diff --check`。

## TASK-0266 自动科研入口与实时只读工作台闭环

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0266 | 让常见科研问题在没有用户手写步骤时生成保守的内部项目工具链，并让本地工作台通过只读投影服务实时显示任务、部分结果、可信度和资格上限 | codex | completed | L2_capability_slice | `readiness/TASK-0266.md`; focused campaign/ops tests; touched Ruff/format/compile; JavaScript syntax; `git diff --check` |

- requested_change: 用户提供科研问题、表征、材料和资源范围后，由程序形成可检查的内部步骤；工作台读取持久化投影并在结果增量到达时刷新，明确区分演示数据、真实投影、过期投影和科学资格。
- affected_packages: `chem_compute_campaign`; `chem_compute_ops`; `apps/research_workbench`。
- dependency_gate: pass for existing project facade, task event files, Pydantic projection models, Plotly/3Dmol renderers and Python standard library HTTP server; no new runtime dependency.
- closure_gate: default internal plan generation; loopback-only read-only projection endpoints with schema validation, path confinement and update events; frontend refresh and visible qualification state.
- mock_dry_run_debt_gate: local fixture and source-backed HTTP tests only; no remote write, real compute, scientific qualification or claim release.
- mainline_eligibility: eligible as a daily usability and observability slice; not a scientific authority or offline background service.
- allowed_action_mode: `implementation_allowed`。
- capability_promotion_target: candidate local autonomous-entry and workbench-observability capabilities; no production promotion.
- boundary: the workbench never executes engines or writes authoritative state; automatic plans may prepare/inspect but do not invent missing scientific parameters or silently submit a job; ambiguous questions and missing materials remain blocked.
- completion_standard: recognized questions with supplied materials receive deterministic per-material `prepare -> status` steps; ambiguous questions and missing materials remain blocked; loopback service validates and serves only the selected projection; file changes emit SSE events; frontend exposes projection state, stale reason, blockers, warnings, evidence refs, authoritative refs, and qualification ceiling.
- verification: TEST-0871; focused campaign/ops `24 passed`, MCP route regression `3 passed`, touched Ruff/format/compile, repository contracts, JavaScript syntax, and diff check.

## TASK-0265 计算化学期刊式图形扩展

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0265 | 根据本地文献样例扩展工作台对 DFT 能量对比及 MD 径向/配位/浓度结果的固定图形展示 | codex | completed | L2_capability_slice | `readiness/TASK-0265.md`; projection tests, touched Ruff/format, JavaScript syntax, browser screenshots/interactions/narrow layout, `git diff --check` |

- requested_change: 用已有可复用前端展示计算化学文献中的 DFT 吸附能/能垒比较图和 MD RDF、配位数、浓度趋势图；保持期刊科研作图风格及增量数据更新。
- affected_packages: `chem_compute_ops`; `apps/research_workbench`。
- dependency_gate: pass for existing Plotly.js and Pydantic projection; no new chart package or copied code needed.
- closure_gate: stable figure/series/point projection -> incremental merge -> fixed responsive scientific renderer; live calculation adapters remain out of scope.
- mock_debt_gate: browser fixtures only; all added example numbers must be visibly identified as illustrative, not paper or calculation results.
- mainline_eligibility: eligible as a direct extension of the existing workbench figure slice.
- allowed_action_mode: `implementation_allowed`。
- capability_promotion_target: candidate local presentation capability only; no scientific-result qualification or promotion.
- completion_standard: supports categorical DFT energy/barrier comparisons and unit-labelled MD line plots for g(r), coordination-vs-distance, coordination-vs-concentration, and hydrogen-bond-vs-concentration; points keep stable IDs/source refs; figures retain SVG export, explicit axes, light publication styling, and responsive layout.
- boundary: no experimental electrochemistry plots, new data analysis, live projection service, MCP installation/registration, or fabricated scientific interpretation.
- verification: projection tests `5 passed`; touched Ruff/format, JavaScript syntax and `git diff --check` passed; browser confirmed 6 rendered Plotly figures, SVG export controls, desktop two-column layout, narrow single-column layout, no horizontal overflow, and no console errors.

## TASK-0264 Codex 项目安装接口

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0264 | 为当前项目提供 Codex 可调用的环境检查、独立副本安装和验证接口；只报告缺失 Python 库，不自动安装外部软件或修改 Codex 配置 | codex | completed | L2_capability_slice | `readiness/TASK-0264.md`; portable installer/interface tests; Ruff/format/compile; `git diff --check` |

- requested_change: Codex 可以用一个稳定入口检查目标电脑、安装本仓库运行副本、得到缺失 Python 依赖提示和机器可读结果；集群软件与科研依赖只作为提示。
- boundary: 不注册本机 MCP、不写全局 Codex 配置、不安装 VASP/Gaussian/Slurm/MPI/MD/ML，不执行真实计算。
- implementation: `tools/codex_install.py` provides `check`, `install`, and `verify`; it reuses the existing portable snapshot installer and returns versioned JSON payloads.
- verification: TEST-0884; current isolated interface regressions and real read-only check; Ruff/format/compile/diff. No actual project installation or MCP registration on this development Mac; Windows/Linux deployment requires target-system verification.

## TASK-0263 科研工作台期刊式图形投影

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0263 | 将本地科研工作台的结果展示统一为可读、可导出、可增量更新的科研图形风格，并支持多条自由能路径 | codex | completed | L2_capability_slice | `readiness/TASK-0263.md`; 投影聚焦测试、Ruff/格式/语法、浏览器交互与窄屏检查、`git diff --check` |

- requested_change: 用户需要期刊式科研图形，而不是深色 AI 仪表盘；自由能图、多路径结果、结构查看和结果记录应保持统一的科研图面规范。
- affected_packages: `chem_compute_ops`; `apps/research_workbench`。
- dependency_gate: pass for the stable projection model, Plotly.js and 3Dmol.js reuse; fail for a real projection endpoint and engine-specific result adapters, which remain downstream work.
- closure_gate: before = fixture data was rendered as a dark dashboard chart; after = reusable projection data can render a light journal-style free-energy figure with incremental points, multiple series, source-linked structure access and SVG export.
- mock_dry_run_debt_gate: fixture-backed only; no scheduler, remote write, real compute, scientific qualification or claim release.
- mainline_eligibility: eligible as a local presentation capability; not promoted as a scientific-result authority.
- allowed_action_mode: `implementation_allowed`。
- completion_standard: white scientific figure surface; explicit axis titles and units; serif publication typography; solid plateaus and dotted transitions; stable series colors; partial states remain visible; result rows retain structure links; narrow layouts do not overflow.
- verification: `uv run --offline pytest packages/chem_compute_ops/tests/test_workbench_projection.py -q`; touched Ruff/format; `node --check apps/research_workbench/app.js`; browser source/structure interaction and overflow checks; `git diff --check`。
- boundary: no Codex native sidebar injection, no MCP installation or registration, no real projection service, no automatic self-upgrade, and no publication/scientific claim is established.

## TASK-0262 统一科研问题入口与内部项目工具链编排

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0262 | 从科研问题、材料、表征和可用资源构造内部计划，并按依赖调用既有项目工具 | codex | completed | L2_capability_slice | 临时执行设计已在登记完成后删除；campaign/DAG/scientific workflow contracts；TEST-0868；聚焦测试、Ruff、compile、repo contracts、diff check |

- requested_change: 用户只提供科研目标、表征、材料和资源；Codex 在内部形成工具步骤，程序统一串接项目工具，用户无需填写任务图或逐步审批。
- affected_packages: `chem_compute_campaign`; `tools/mcp`; source-backed MCP regression in core tests.
- dependency_gate: pass for existing project facade, project operation guards, and campaign research-question classifier; fail for autonomous scientific method selection, persistent project discovery, full engine closure, or scientific qualification.
- closure_gate: before = Codex manually dispatched each project tool call; after = one MCP call executes an explicit internal ordered step list and returns one receipt. The model still authors the internal step list.
- mock_dry_run_debt_gate: tests use injected invokers and source-backed router dispatch; no live scheduler, remote write, real compute, or result qualification. This remains L2 contract/fixture evidence only.
- mainline_eligibility: eligible because this connects current project tools into one user-facing research entry and stops at the first blocker.
- allowed_action_mode: `implementation_allowed`.
- capability_promotion_target: add `capability.campaign.autonomous_project_tool_orchestration` as fixture-validated candidate; no promotion.
- completion_standard: stable internal plan identity; Chinese and English common research-question classification; dependency-ordered tool calls; unknown tools and malformed requests blocked; failed prerequisites stop later steps; existing project tools retain operation-level authorization and path/resource checks; no local MCP registration.
- verification: TEST-0868 focused selectors and touched static checks; repository contracts and diff check.
- boundary: no scientific reasoning model is implemented; no autonomous end-to-end campaign, remote execution, result acceptance, claim release, or publication-ready conclusion is established.

## Daily VASP automation completion

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0259 | Native Slurm arrays with independent directories and aggregate budget reservations | codex | completed | L3_real_compute_or_infra | `readiness/TASK-0259-0261.md`; TEST-0867: isolated array 43705; exact child records, budget, hashes, uncertain-reply recovery and cancellation scope |
| TASK-0260 | Durable detached stage worker with stop, deadlines and fresh operation authorization | codex | completed | L3_real_compute_or_infra | TEST-0867: independent worker submitted frequency job 43707 after accepted static results; zero modes correctly blocked thermochemistry; bounded developer validation only |
| TASK-0261 | Verified WAVECAR/CHGCAR electronic restart into a new directory | codex | completed | L3_real_compute_or_infra | TEST-0867: 43708/43709/43710 completed with electronic convergence and explicit checkpoint-read log markers; fixed-cell supported methods only; no scientific promotion |

## Daily VASP Project Usability

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0255 | G03/G04: final complete force blocks and selective-direction metrics | codex | completed | L2_capability_slice | `readiness/TASK-0255-0258.md`; TEST-0866, final force/parser regressions pass; unsupported mixed/skew masks explicitly unavailable |
| TASK-0256 | G01/G02/G05/G08: queued scheduling, project concurrency and explicit launch configuration | codex | completed | L2_capability_slice | TEST-0866; busy-node, scheduler negatives and isolated Slurm jobs 43676/43677/43678 pass; no VASP product run |
| TASK-0257 | G06/G08/G10: adopt existing jobs, restart branches and remote-only input preparation | codex | completed | L2_capability_slice | TEST-0866; owner/path/ticket tests, remote input hash readback and live terminal-job adoption; geometry restart only, no binary electronic checkpoints |
| TASK-0258 | G02/G07/G09/G10: project scientific checks, stage progression and free-energy components | codex | completed | L2_capability_slice | TEST-0866; failed-gate, next-stage and explicit frequency/eV regressions pass; active-session bounded progression, no background service or scientific promotion |

## TASK-0251 Complete audit result evidence

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0251 | Complete streaming log evidence and Gaussian family checks; VASP input/context continuation tracked in TASK-0252 | codex | completed | L2_capability_slice | `readiness/TASK-0251.md`; real/synthetic log regressions, affected parser/MCP tests and static checks |
| TASK-0252 | Complete project continuation, cancellation and safe recovery | codex | completed | L2_capability_slice | Project facade, reusable authorization, scheduler ports, recovery contracts; durable restart and isolated backend tests |
| TASK-0253 | Complete independent delivery, upgrade/rollback and truthful capability metadata | codex | completed | L2_capability_slice | Portable installer, plugin contract, queue generators, daily prompts; fresh install and regression checks |
| TASK-0254 | Close remaining local writer and analysis semantics gaps | codex | completed | L2_capability_slice | Shared artifact/file protection, method adviser and evidence tools; collision/numerical negative tests |

## TASK-0250 Daily MD analysis semantics

| Task ID | Objective | Owner | Status | Level | Required reading and verification |
| --- | --- | --- | --- | --- | --- |
| TASK-0250 | Remove ordinary-statistics reference gate and clarify histogram/MSD limits | codex | completed | L2_capability_slice | `readiness/TASK-0250.md`; TEST-0860: daily/controlled analysis tests, numeric negatives, touched static checks |

## TASK-0249 Portable daily delivery

| Task ID | Title | Owner | Status | Level | Required reading and acceptance |
|---|---|---|---|---|---|
| TASK-0249 | Repair portable packaging and ordinary-mode plan guidance | codex | completed | L2_capability_slice | `readiness/TASK-0249.md`; TEST-0859: relocated startup, manifest tamper tests, mode-aware plans and isolated locked-runtime startup |

## TASK-0248 Audit operation safety

| Task ID | Title | Owner | Status | Level | Required reading and acceptance |
|---|---|---|---|---|---|
| TASK-0248 | Close stale authorization and output-overwrite paths | codex | completed | L2_capability_slice | `readiness/TASK-0248.md`; parent revocation negatives, exclusive output writes, download collision tests; bounded remote guard smoke for MD changes |

## TASK-0247 Audit result correctness

| Task ID | Title | Owner | Status | Level | Required reading and acceptance |
|---|---|---|---|---|---|
| TASK-0247 | Repair audit result correctness defects | codex | completed | L2_capability_slice | `readiness/TASK-0247.md`; parser and gate negatives, bounded analysis tests, touched static checks; no promotion |

## TASK-0246 Daily Codex Computation

| Task ID | Title | Owner | Status | Level | Area | Side effects | Records | Notes |
|---|---|---|---|---|---|---|---|---|
| TASK-0246 | Unify ordinary computation without research bureaucracy | codex | completed | L2_capability_slice | MCP mode policy, scoped project execution, engine technical checks and agent instructions | isolated developer validation only; no scientific claim or global MCP replacement | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER | Reading and gates: `docs/execution/readiness/TASK-0246.md`; validation: TEST-0856. Ordinary VASP/Gaussian submit/status/collect/analyze verified on real short jobs. Controlled governance remains opt-in. Complex/restart families, other backend live acceptance and installed-copy update remain separate. |

## Purpose

This registry is the single source of truth for implementation sequencing, task status, required reading, acceptance criteria, and next work. It replaces long roadmap documents.

## Read when

- Starting or resuming a task.
- Deciding what to implement next.
- Checking whether a task is blocked, completed, or not yet ready.
- Determining which documents Codex should read for a task.

## Do not use for

- Detailed design prose. Use the relevant contract doc or ADR.
- Execution evidence for ledgered `L2`/`L3` work. Use `TASK_LOG.md`, `PR_LEDGER.md`, and `TEST_EVIDENCE.md`.
- Historical discussion. Use ADRs, decision log, and PR history.

## Task Status Model

| Status | Meaning |
|---|---|
| `candidate` | Worth considering, not yet selected for implementation. |
| `ready` | Scope, required reading, completion standard, and verification are clear. |
| `in_progress` | Actively being changed in the current branch. |
| `blocked` | Cannot proceed without external input, dependency, or explicit decision. |
| `completed` | Merged or committed with the required closeout evidence for its protocol tier. |
| `deferred` | Valid task, intentionally postponed. |
| `rejected` | Not part of the target plan. |

`completed` means the task was executed with the required closeout evidence for its protocol tier.
`completed` does not mean the produced capability is promoted or safe to use as a downstream dependency.

## Capability-Gated Admission Fields

Historical task status is not enough to determine readiness. Each future ready or active task must also carry capability-gated admission metadata in a Task Readiness Report or concise task note.

| Field | Meaning |
|---|---|
| `task_execution_status` | Detailed execution classification for the current request. Recommended values: `candidate`, `triaged`, `blocked_by_dependency`, `blocked_by_closure`, `design_only`, `scaffold_allowed`, `implementation_ready`, `integration_ready`, `closed_loop_verification_ready`, `in_progress`, `completed_task`, `deferred`, `rejected`. |
| `dependency_gate` | Pass/fail statement covering required upstream capabilities, required promotion levels, and missing blockers. |
| `closure_gate` | Pass/fail statement covering the closure path, closure level before/after, and mock or dry-run edges still on the mainline path. |
| `mock_debt_gate` | Declares unresolved mock, dry-run, fixture, parser-replay, or authorized-noop debt and the promotion ceiling it blocks. |
| `mainline_eligibility` | Whether the task reduces closed-loop distance, replaces a weaker edge, promotes a capability, or is blocked from mainline work. |
| `Allowed action mode` | Exactly one of `analysis_only`, `design_only`, `scaffold_only`, `implementation_allowed`, `integration_allowed`, `promotion_allowed`, or `repair_allowed`. |
| `capability_promotion_target` | The capability status and promotion level the task is allowed to move. |

## Execution Rules

- Each `L2_capability_slice`, `L3_real_compute_or_infra`, or capability milestone batch must have exactly one registry row before or during execution. `L0_trivial` and fast-lane `L1_repair` changes do not need task rows unless they escalate or the operator asks for one.
- Use the protocol level from `docs/03_CODEX_EXECUTION_PROTOCOL.md`: `L0_trivial`, `L1_repair`, `L2_capability_slice`, or `L3_real_compute_or_infra`.
- Each `L2_capability_slice` or `L3_real_compute_or_infra` ready task must include a required reading pack.
- Each `L2_capability_slice` or `L3_real_compute_or_infra` ready or active task must have a Task Readiness Report or equivalent task note with dependency gate, closure gate, mock debt gate, mainline eligibility, and allowed action mode.
- `L1_repair` tasks may use a concise task note and focused validation when they do not change public contracts, capability maturity, scientific defaults, or real infrastructure.
- The required reading pack should be the smallest sufficient set; do not default to reading every architecture document.
- Long-lived architecture decisions go to ADRs, not this registry.
- Current status belongs here, not in chat logs or scattered documents.
- After `L2`/`L3` completion, summarize the task or batch outcome in `TASK_LOG.md` and keep this registry row concise. For small `L0`/`L1` work, keep evidence in the commit message and final report unless escalation conditions require ledger records.

## Capability Milestone Batch Rules

- Prefer a capability milestone batch when 3-6 strongly related queue items or internal checkpoints advance one closure path with the same reading pack, main risk class, acceptance path, and batch closeout validation.
- Default task intake is batch-first: run `python tools/agent_task_queue.py next --write`, then select the next 3-6 dependency-ready items from `docs/execution/AGENT_TASK_QUEUE.md` / `docs/execution/AGENT_TASK_QUEUE.json` as one batch window. Use `docs/execution/AGENT_FULL_IMPLEMENTATION_TASKS.md` / `docs/execution/AGENT_FULL_IMPLEMENTATION_TASKS.json` as the complete design-derived backlog when the precision queue needs expansion. Use a single item only when fewer than 3 eligible items exist, the next item hits a hard boundary, or the available items have unrelated dominant risks.
- A batch registry row must state the batch goal, internal checkpoints, unified observable acceptance path, batch-level verification command, and split/rollback condition.
- Batch-internal checkpoints are not independent task rows, ledger rows, commits, or PR reports unless they are independently committed, change capability maturity, change public contracts, trigger real compute, or cross authorization/security/remote-mutation boundaries.
- Do not use batch mode to hide unrelated work, promote capabilities by implication, weaken scientific/authorization/evidence boundaries, or combine checkpoints with different dominant risks.

## Current Priority Lane

Until a newer ready task row explicitly supersedes this lane, the default mainline is a VASP closed-loop validation batch. It must use current source, construct/render one bounded input, run the narrowest credible validation on the available user-owned backend, collect and parse the result, and perform task-family-specific scientific checks. Product `ResearchDecisionPackage`, TaskCenter/StateCenter, authorization, artifact, and evidence paths remain separate integration targets; their unfinished state does not block developer validation. `TASK-0051` completed the current VASP renderer file-manifest slice in `INIT-0117`; the next mainline batch must be selected by the next startup context rather than by stale task history.

Do not start broad MCP completeness work, UI/API/report projection, engine expansion, design-tree maintenance, or ledger-only cleanup ahead of this lane unless the task row names it as the blocker. The next mainline task must state the closure level before and after, one dominant risk, one observable acceptance path, and the narrowest validation command.

## Status Conflict Resolution

- Task queue, current priority, task status, required reading, completion standard, and verification command conflicts resolve to this registry.
- Capability maturity, promotion readiness, closure level, mock debt, and downstream usability conflicts resolve to `docs/execution/CAPABILITY_REGISTRY.md`.
- Validation result conflicts resolve to `docs/execution/TEST_EVIDENCE.md`; summaries in `TASK_LOG.md` or `PR_LEDGER.md` cannot exceed the recorded command result.
- Durable architecture or process decision conflicts resolve to ADRs and `docs/execution/DECISION_LOG.md`.
- Design-tree queue and index files are development-time context; they do not override repository task status, capability maturity, product contracts, or validation evidence.
- When sources disagree, the stricter or blocking source wins until the stale source is corrected in a scoped update.

## Capability-Slice Selection Rules

- Prefer tasks that advance a real parser, renderer, validator, provider, runner, campaign, knowledge, CLI/API, fixture replay, dry-run evidence, or authorized compute capability.
- When a target design already exists, select design-backed fill-in batches by default: map the design gap, current abstractions, reusable official/OSS behavior, and relevant legacy references, then implement the largest safe 3-6 item batch with one observable acceptance path.
- Do not select standalone receipt-field, metadata-alignment, ledger-wording, rename, or process-doc tasks unless they block a capability acceptance test.
- If a field, registry row, or ledger entry is needed for observability, include it in the capability task instead of opening a separate task.
- A valid capability task or batch should have a concrete fixture/replay/dry-run/mock/authorized-compute acceptance path, an internal object or adapter output, an evidence/provenance/gate/CLI/API observable result, and focused checkpoint validation plus one batch closeout validation.
- For task creation, keep required reading packs compressed to the architecture route plus only necessary docs, ADRs, registries, and package `AGENTS.md` files.
- Inner-loop validation should start with touched tests and affected package tests; run the repo verifier inside the loop only when package boundaries can be affected. Full `uv run pytest` and `uv run pre-commit run --all-files` are required for commit readiness when the task or batch row says so, at batch close, or for public/cross-package contract changes.
- Query `chem-design-kb` before broad manual document reading and then read only the original source documents returned by the gate/query.
- Do not select MCP-completeness work as mainline unless the current capability slice requires that MCP tool for retrieval, tool invocation, verification, or authorized operation.
- Do not select UI/API/report projection ahead of the research-decision chain, authoritative state, TaskGraph compilation, authorization, artifact/provenance, evidence, and repair reentry gates.

## Implementation Phases

| Phase | Focus | Entry criteria | Exit criteria | Status |
|---|---|---|---|---|
| P0 | Repository and governance baseline | Greenfield repository exists | GitHub, CI, lockfile, core guardrails, evidence governance, provider/source registry exist | completed |
| P1 | Execution-system closure | P0 complete | Document routing, task status model, templates, verifier guardrails, and near-term task queue are established | completed |
| P2 | Source/provider dry-run vertical slice | P1 complete | One provider adapter can run without secrets, record source metadata, and produce non-claim evidence | ready |
| P3 | Artifact/provenance vertical slice | P2 complete | Dry-run artifacts, receipts, provenance events, and evidence records connect end to end | candidate |
| P4 | Parser fixture replay vertical slice | P3 complete | One engine parser replays fixtures and records evidence ceilings without real compute | candidate |
| P5 | First engine plugin skeleton | P4 complete | One engine plugin uses core contracts for render/parse/validate without real compute | candidate |
| P6 | Authorized no-op runner and compute ledger flow | P5 complete | Compute authorization, runner profile, budget gate, and receipt logging work without external infrastructure | candidate |
| P7 | Real provider, engine, and campaign expansion | P6 complete | Incremental adapters for literature, structures, VASP, Gaussian, MD, ML, and campaign planning | candidate |

Phase labels are historical sequencing aids, not proof of capability maturity.
Completed P7-adjacent tasks do not overrule failed dependency gates or closure gates in upstream capability clusters.
Capability maturity and downstream usability are tracked in `docs/execution/CAPABILITY_REGISTRY.md`, not inferred from the highest completed phase row.

## Active Queue

TASK-0206 续进（TEST-1097，2026-11-03）：旧 NEB 汇总器现核对 VASP-4/5 POSCAR 原子数与力表、`IMAGES + 2` 目录数、从零开始且递增的曲线坐标及连续图像编号；异常图像/曲线均为 partial，任务族验收阻断且无无效势垒。图像目录按数值排序并支持三位目录名。NEB 定向测试 16 passed，VASP 家族测试 86 passed，Ruff、格式、编译、仓库契约和 diff 检查通过。仅当前源码及临时夹具，无安装同步、真实 SSH/SLURM/NEB 或晋升。

TASK-0206 续进（TEST-1096，2026-11-03）：VASP 提交服务不再在项目签名 profile catalog 缺失时回退旧 signed index；缺失、symlink、无效 catalog 均在 S3、SSH/SCP、runner、service 构造前阻断。用真实 Ed25519 临时身份验证旧 index A、新 catalog B、删除 catalog 后不能恢复 A；工厂专项 32 passed。Ruff、格式、编译、仓库契约、文本卫生和 diff 检查结论见 TEST-1096。当前源码/临时项目，无安装同步、不可变后端部署、SSH/SLURM、真实 NEB 或能力晋升；有效签名旧 catalog 前缀的回放仍需独立单调 authority 识别。

TASK-0212 续进（TEST-1095，2026-11-03）：项目收集可显式接入原签名 VASP 来源；提交结果的 scheduler job ID 会进入 facade 项目事件。收集预检恢复并核对签名项目和提交目录，以持久事件中的当前项目/引擎/目录/目标/远端目录与 scheduler job ID 建立任务关联，再要求当前项目 lease 覆盖签名来源目标和远端目录。合法签名内部任务键可与 facade 名不同，但只能经持久事件作业号匹配；缺事件、提交结果未知或任一绑定漂移在收集前阻断。修复项目工具 schema 对 native VASP 请求 `$defs` 的遗漏。完整 project router 221 passed，14 项专项通过；Ruff、编译、仓库契约、文本卫生和 diff 检查通过。验证见 readiness/TASK-0212.md、INTERFACE_REGISTRY、OSS-1095、TEST-1095；无 SSH、真实计算、安装同步、共享权威或晋升。generic issuer/trust profile、其他引擎来源、真实后端资格与生产验收仍开放。

TASK-0212 续进（TEST-1094，2026-11-03）：VASP 项目只读收集/分析在完整文件集、本地重读大小与哈希、远端 SHA-256 全部核验后生成版本化观察摘要，摘要固定标记未认证；传输大小/本地文件身份或字节漂移阻断收集和 parser，并不返回摘要。Core 观察合同 13 passed、project router 210 passed，Ruff/format/compile、仓库契约、文本卫生和 diff 检查通过；完整 Core 收集因本机缺少可选 typer、psycopg2 依赖有 30 个模块无法收集。复用见 OSS-1094、接口见 INTERFACE_REGISTRY、验证见 TEST-1094；generic issuer/trust profile、共享权威、其他引擎与本地导入观察、真实后端资格及生产验收仍开放，任务保持 `in_progress`，无真实远端/计算/安装同步或晋升。

TASK-0212 续进（TEST-1089，2026-11-03）：收集入口可显式要求认证来源，成功的原签名 VASP 来源才报告认证完成；普通通用远端传输和本地导入明确标记为非认证并在委托/读取前阻断，预览仍保持计划状态，未要求认证时的普通收集保持兼容。验证见 readiness/TASK-0212.md、OSS-1089、TEST-1089；当前源码和隔离测试，无远端/真实计算/安装同步或晋升。generic issuer、共享权威、真实科学后端资格及生产验收仍开放，任务保持 `in_progress`。

TASK-0212 续进（TEST-1090，2026-11-03）：项目级收集和 VASP 项目分析 facade 传播认证来源要求；generic remote/local 路径在 lease、ticket、transfer 或 parser 委托前 fail-closed，并明确返回非认证来源，未要求认证时保持兼容。验证见 readiness/TASK-0212.md、OSS-1090、TEST-1090；当前源码和隔离测试，无远端/真实计算/安装同步或晋升。generic issuer、签名 source attestation、共享权威、真实科学后端资格及生产验收仍开放，任务保持 `in_progress`。

TASK-0212 续进（TEST-1092，2026-11-03）：低层与项目收集 schema 接入严格版本化 generic source attestation，嵌套身份引用拒绝额外字段，project facade 在 generic、VASP 只读和 MD 分支前 fail-closed；真实 Ed25519 签名回执在没有配置受信 verifier 时仍于收集前阻断。相关回归 240 passed、入口专项 7 passed、Ruff/format/compile、仓库契约和 diff check 通过。深层字典/列表嵌套及冲突回执均在收集前拒绝。验证见 readiness/TASK-0212.md、OSS-1092、TEST-1092；无远端/真实计算/安装同步或晋升。部署 issuer、共享权威、收集后 digest/readback 认证、真实科学后端资格与生产验收仍开放，任务保持 `in_progress`。

TASK-0212 续进（TEST-1093，2026-11-03）：Ops Ed25519 来源验证器拒绝带非空 `source_revocation` 引用的单份回执，并以 `attestation_revoked` 与发行密钥撤销区分。修复前攻击用例 1 项 RED，修复后 Core/Ops 专项 14 passed，静态/编译/仓库契约通过；当前不读取撤销引用目标，仍按 fail-closed 处理。验证见 readiness/TASK-0212.md、OSS-1093、TEST-1093；无远端/真实计算/issuer 部署或晋升。generic issuer、可信 profile 加载、收集后 digest/readback、共享权威和生产资格仍开放，任务保持 `in_progress`。

TASK-0212 续进（TEST-1085，2026-11-03）：原签名配置和身份仍保留时，已完成的四文件物化解析按原签名证据时间验证历史配置及原运行配置，解除旧执行授权到期和无关提交/传输/渲染依赖对只读解析的阻止。仅物化解析使用禁传输运行器，完整原链/最新记录/当前项目范围与文件身份仍复核；其他操作保留当前授权和环境要求。读取包见 readiness/TASK-0212.md、INTERFACE_REGISTRY、OSS-1085；源码与隔离本地验证，无远端/真实引擎/共享写入/安装同步或晋升。配置丢失、跨机身份、通用来源发行、共享权威与科学后端验收仍开放，任务保持 `in_progress`。

TASK-0212 续进（TEST-1082，2026-11-03）：已保存的 ML/VASP 解析检查点增加标准只读 MCP 检查入口，三个模式均只核内存结构与绑定摘要。VASP 检查点升 v2，去除完整来源定位请求并拒绝旧 v1；实际解析摘要不变。读取包见 readiness/TASK-0212.md、INTERFACE_REGISTRY、OSS-1082；验证仅当前源码与隔离 stdio，无远端/真实计算/持久写入/安装同步或晋升。来源发行认证、普通持久目录续接、长期离线恢复、共享权威及真实科学后端验收仍开放，任务保持 `in_progress`。

TASK-0212 续进（TEST-1078，2026-11-03）：普通原服务提交的最新已确认归档现可在独立当前本地权限下安全发布原文件名；原固定库保存独占占用、发布前准备和完整完成回执，未知状态停止，完成重放及检查仅读。前序原生输出恢复/实际解析/持久归档见TEST-1075/1076/1077。允许多原文件顺序落同一既有目录，不提供组事务；普通持久目录解析接续、长期离线恢复、未知占用显式对账、真实后端和共享生产资格仍开放，任务保持 `in_progress`，无能力晋升。读取包沿用 readiness/TASK-0212.md、现有产物/runner合同和docs/08、14及OSS-1078；验证上限以TEST-1078为准。本轮允许外部临时SQLite及真实本地文件/ArtifactStore测试写入，不允许共享存储、远端或科学计算。

| TASK-0210 | Persist ResearchDecisionPackage, TaskCenter admission, and StateCenter records | codex | completed | L2_capability_slice | ops-owned local durable authority adapter over the existing SQLite CAS store; typed package/admission/state reconstruction | no real compute; local SQLite fixture writes only; no shared database/object-store, queue, runner, remote action, Codex config, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE | Completed as local engineering validation. The slice persists and reconstructs the evidence-bound ResearchDecisionPackage, TaskCenter admission, StateCenter transition, and StateCenter explanation with schema/object hashes, upstream binding, full admission/state/source revalidation, idempotent replay, conflict detection, and tamper refusal. It remains `engineering_validation_only` / candidate and does not establish production authority, event replay, final-input approval, runner dispatch, scientific success, claim release, or `promoted_production`. Readiness: `docs/execution/readiness/TASK-0210.md`. |
| TASK-0211 | Harden MCP/Skill parity, router authority, and engine runbook contracts | codex | completed | L2_capability_slice | Windows Skill stocktake, source/install/process parity, router-only invocation, wrapper catalog, version traceability, execution decision/authority context, VASP/Gaussian generated references, MD/ML runbooks | no real compute; local source tests, temporary parity manifests, and Skill validation only; no Codex config, SSH, SLURM, scheduler, remote, object-store, or production authority write | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, CAPABILITY_REGISTRY | Completed as source-backed engineering validation. Installation sync and fresh-process parity completed on 2026-09-24 with `config_updated=false`; direct servers remain diagnostic-only and scientific/production qualification is not implied. Readiness: `docs/execution/readiness/TASK-0211.md`. |
| TASK-0212 | Resolve MCP execution decisions from durable authority records | codex | in_progress | L2_capability_slice | Ops-owned versioned/revocable decision records over DurableStateStorePort; router readback of four decision objects plus TaskCenter and StateCenter snapshot | no real compute; local SQLite, immutable local ArtifactStore and current-source MCP/parser tests only; writes stay in external temporary test roots; no SSH, SLURM, scheduler, Codex config, shared database/object-store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, CAPABILITY_REGISTRY | Readiness: `docs/execution/readiness/TASK-0212.md`. Completed durable readback/admission; MD decision-bound protocol-byte consumption, ticket-authorized local materialization/readback and publication-time authorization recheck; Gaussian method/basis/solvent/keyword consumption and approved-input byte materialization/remote readback (TASK-0231); VASP decision-context-required rendering, PBE/PBEsol/RPBE/revPBE exchange-correlation mapping, slab-vacuum geometry validation, and locally authorized final-input byte materialization/readback including policy-ordered POTCAR SHA-256/length binding; ML required four-decision context with frozen dataset/feature/split authority, compiled request bytes and ticket-authorized exclusive local file materialization/readback; four-engine canonical parser packages plus validated MCP lifecycle-chain persistence/reconstruction; actual parse/qualify handler wiring for explicit engineering replay/evaluation backends, source-byte-bound receipts, read-only previews and completed-stage retries; verified local collect-to-parse-to-qualification with immutable v2 collection facts and exact v1 history/hash compatibility; original daily seven-file collection/archive/materialization recovery connected to actual VASP directory parsing with original receipts, post-parse revalidation and stable new-process replay. Ordinary original submission output/parse/durable archive checkpoints: TEST-1075 / TEST-1076 / TEST-1077. 原提交已发布文件回执丢失后，可用独立当前记录权限、完整最新pin及文件/记录预算显式确认；新pin接实际四文件解析及独立进程仅读恢复，旧v1状态与历史授权保留，验证见 TEST-1083。原暂存双链接可经独立清理权限、固定持久intent/receipt和单次精确unlink恢复，再接独立确认及原parser；未决intent不重试、完成双pin仅读允许主记录合法推进，验证见 TEST-1084。Still open: authenticated generic remote collection ingestion/source issuance, shared production authority, real scientific backend qualification and production acceptance. Gaussian source URI remains part of its parsing identity. MD/ML local byte checkpoints: TEST-0939 / TEST-1069 / TEST-1070; parser/persistence, routing, collection and materialized-real-parser checkpoints: TEST-1071 / TEST-1072 / TEST-1073 / TEST-1074. No capability promotion. |
| TASK-0213 | Require complete decision bindings in MD and ML final-input approval | codex | completed | L2_capability_slice | Shared final-input approval gate; require ResearchDecisionPackage, MethodDecision, ModelingDecision, and ParameterDecisionSet refs to match the decision-bound input manifest across VASP, Gaussian, MD, and ML | no real compute; local fixtures only; no engine execution, remote command, scheduler, object-store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed as source-backed contract validation. The shared gate now rejects missing RDP/MethodDecision/ModelingDecision refs for decision-bound manifests; ParameterDecisionSet was already mandatory and is checked against the manifest. Candidate/engineering-validation maturity unchanged. Readiness: `docs/execution/readiness/TASK-0213.md`. |
| TASK-0214 | Bind execution MCP calls to an admitted TaskGraph node | codex | completed | L2_capability_slice | Require the caller's task-node ref to resolve inside the same persistent ResearchDecisionPackage/TaskGraph/TaskCenter/StateCenter authority and match that node's complete decision refs before execution handlers run | no real compute; local SQLite and fake MCP fixtures only; no remote, scheduler, engine, shared-store, claim, or promotion action | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed source-backed node-level authority admission; R-03 follow-up in `8de57a8` / `TEST-0821` adds persistent MCP action-to-node lifecycle binding and replay. Candidate/engineering-validation maturity unchanged; no remote or engine execution, shared production authority, scientific result, or production readiness is implied. Readiness: `docs/execution/readiness/TASK-0214.md`; evidence: `TEST-0794` (node admission), `TEST-0821` (action lifecycle). |
| TASK-0230 | Make remote VASPKIT probing and POTCAR materialization operational | codex | completed | L3_real_compute_or_infra | Replace static `vaspkit_seen` audit flag with an optional remote executable probe and enable project-bound, ticket-authorized remote POTCAR generation with redacted verification | yes; one read-only remote capability probe and one bounded POTCAR write under the explicit `zzh` calculation project after a project-scoped ticket and preflight | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, COMPUTE_RUN_REGISTRY | Source tests, installed sync, real remote probe, and exact-workdir POTCAR write completed. Remote result is tool/input-materialization evidence only; no scheduler submission, VASP run, scientific result, or production promotion is implied. Readiness: `docs/execution/readiness/TASK-0230.md`. |
| TASK-0231 | Close Gaussian approved-input byte materialization and remote readback | codex | completed | L3_real_compute_or_infra | Bind final Gaussian GJF bytes to final-input approval, materialize them in an isolated local directory, stage the exact files through the controlled transfer path, and verify remote names, sizes, and SHA-256 values | one bounded local materialization and one isolated remote file-stage/readback validation only; no Gaussian executable, scheduler submission, result collection, scientific qualification, or claim release | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPUTE_RUN_REGISTRY | R-04 is closed at the input-transfer boundary. Current-source MCP new-process validation used the 7-day ticket `auth.task-0231-gaussian-project-20261005-v2`; remote `input.gjf` readback matched 145 bytes and SHA-256 `45d0138ac316c4c1a221445ef47c268960285b6bc6a0bfa09b819245650d350f`. Evidence: `TEST-0822`, `TEST-0827`, `B:\Chem_Compute\evidence\TASK-0231\r04_gaussian_20261005\remote_stage_manifest_v2.json`, and the external `.execution.jsonl` record. No Gaussian launch, scheduler submission, scientific qualification, claim release, or production promotion. Readiness: `docs/execution/readiness/TASK-0231.md`. |
| TASK-0232 | Close VASP slab + adsorption real-output qualification slice | codex | completed | L2_capability_slice | Read isolated `OUTCAR`, `vasprun.xml`, and `CONTCAR` directories for clean slab, isolated adsorbate, and slab-plus-adsorbate runs; bind file hashes and structure expectations; calculate adsorption energy only after convergence, reference, method, surface, coverage, and k-point gates pass | no formal scientific submission in the implementation checkpoint; cluster smoke remains a separately authorized bounded validation; no claim release or production promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY | Source checkpoint completed in `TEST-0828`: real-output directory parser, three-run adsorption analysis, failure gates, and the new `vasp_real_adsorption_qualify` MCP tool are covered. The old fixture parser remains fixture-only. This task does not prove a VASP executable ran on the cluster, does not close R-05, and does not promote capability. Readiness: `docs/execution/readiness/TASK-0232.md`. |
| TASK-0233 | Make Chem MCP usable for multi-project exploratory computation | codex | completed | L2_capability_slice | project authorization lease, automatic internal ticket/lifecycle generation, risk-separated router entrypoints, existing-layout compatibility, actionable diagnostics, and scientific-warning projection | no real compute; source-backed tests, isolated local stores, source MCP subprocess, read-only remote probes, and local installed-copy sync only; no scheduler submit/cancel/delete, no overwrite, no claim release | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY | Completed as source-backed engineering validation for the R-15 through R-24 repair slice. Project lease reuse, automatic internal ticket/lifecycle binding, read-only status/preview behavior, VASP staging order, MD/ML truthful facades, warning projection, path isolation, authority diagnostics, and the current public submit/collect schema are covered by `TEST-0832`/`TEST-0833`/`TEST-0835`/`TEST-0840`. R-17 remote VASP staging/readback and R-24 repository authority-database provenance remain open; no scientific result or production promotion is implied. Readiness: `docs/execution/readiness/TASK-0233.md`. |
| TASK-0234 | Separate exploratory execution modes from controlled authority | codex | completed | L2_capability_slice | assist/reproducible/controlled mode resolution, safe local exploration allowlist, mode-aware router schemas and run summaries, and preservation of strict authority for remote or mutating operations | no real compute; source-backed router and facade tests only; no scheduler submit/cancel/delete, remote write, authority database mutation, claim release, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed source-backed mode-boundary slice. `assist`/`reproducible` bypass only the complete decision/lifecycle gate for local previews, parsing/qualification projections, bounded default-target MLIP single-structure scoring, and bounded local VASP structure candidate/analysis operations; discovery defaults to `assist` and exposes an explicit `controlled` schema view; path, target, resource, write, batch, scheduler, shell, transfer, cancellation, and other mutating controls remain blocking. Geometry optimization, NEB local optimization, genetic search, preoptimization, VASP reevaluation rendering, materialization, and submission remain strict. Controlled mode remains fail-closed. Strict VASP modeling handlers now recover the verified router context from the request scope. Evidence: `TEST-0841` and final regression `TEST-0842`; no scientific capability, claim release, or production promotion implied. Readiness: `docs/execution/readiness/TASK-0234.md`. |
| TASK-0235 | Add engine-specific remote GROMACS execution entrypoint | codex | completed | L2_capability_slice | MD engine adapter, cluster module execution, Slurm submission plan, bounded artifact collection contract, and project MD facade integration | no product run in this slice; source-backed tests and simulated remote transport only; no real scheduler submit/cancel/delete, overwrite, or scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed the GROMACS-specific cluster path. The local process validates target/workdir scope, resolved remote-root paths, input `.tpr`, output names, module/executable selection, and resource ceilings, then delegates the engine command to the existing cluster transport and Slurm boundary. `assist`/`reproducible` may preview and read status; submit/collect remain authorization-bound. Evidence: `TEST-0843`, commit `e17807c`. Scientific warnings remain non-blocking; scheduler availability, trajectory qualification, scientific correctness, claim release, and promotion remain open. Readiness: `docs/execution/readiness/TASK-0235.md`. |
| TASK-0236 | Complete remote GROMACS artifact transfer and local MD analysis handoff | codex | completed | L2_capability_slice | GROMACS result collection, project-local artifact transfer, trajectory/energy/log manifest binding, and MD analysis handoff | no product run in this slice; source-backed tests and simulated transfer only; no real scheduler submit/cancel/delete, overwrite, or scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed the project-local remote collection boundary. Declared GROMACS artifacts now move through `remote_transfer_get`, remain confined to the project root and declared remote workdir, carry local/remote SHA-256 receipts, reject missing/unsafe/overlapping files, and expose trajectory/energy/log/structure paths to downstream MD analysis. Scientific sampling, convergence, diffusion, claim release, and promotion remain separate gates. Evidence: `TEST-0844`, code commit `c2d2e58`. Readiness: `docs/execution/readiness/TASK-0236.md`. |
| TASK-0237 | Add remote GROMACS analysis and project result feedback | codex | completed | L2_capability_slice | Cluster-side GROMACS energy/MSD analysis, project-local transfer of generated analysis artifacts, and structured MD result feedback | no product run in this slice; source-backed command tests and simulated remote transfer only; no real scheduler submit/cancel/delete, overwrite, or scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed the narrow `analyze` path. The cluster-provided GROMACS executable receives structured, path-confined energy/MSD parameters; declared `.xvg` outputs return through `remote_transfer_get` with local/remote SHA-256 binding; project feedback exposes observations and scientific warnings without promotion. Local GROMACS/OpenMM installation is not added, and an energy/MSD file is not treated as scientific qualification. Evidence: `TEST-0845`; code commits `d5a2653` and `5c1e1de`. Readiness: `docs/execution/readiness/TASK-0237.md`. |
| TASK-0238 | Add Gaussian project result feedback after cluster collection | codex | completed | L2_capability_slice | Project-level Gaussian log collection/parsing feedback over the existing cluster runtime and transfer boundaries | no product run in this slice; source-backed parser/transfer tests and simulated remote collection only; no local Gaussian installation, scheduler submit/cancel/delete, overwrite, or scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed the local/remote Gaussian log feedback edge. The project facade confines local logs to the project, routes remote logs through `remote_collect_gaussian_outputs`, reuses `gaussian_parse_log_summary`, and returns observations, possible explanations, experiment correspondence, uncertainty, and next steps. Parser success, `Normal termination`, SCF values, frequencies, and thermochemistry remain non-promoting. Evidence: `TEST-0846`; code commits `bdebecc`, `788eefa`, and `ad11cb7`. Readiness: `docs/execution/readiness/TASK-0238.md`. |
| TASK-0239 | Add VASP project result feedback after cluster collection | codex | completed | L2_capability_slice | Project-level VASP output collection/parsing feedback over the existing cluster runtime and transfer boundaries | no product run in this slice; source-backed parser/transfer tests and simulated remote collection only; no local VASP installation, scheduler submit/cancel/delete, overwrite, or scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed the local/remote VASP feedback edge. `chem_compute_project_analyze` now exposes energy, maximum force, convergence, structure-file observations, SHA-256-bound collected artifacts, and non-blocking scientific warnings. Evidence: `TEST-0847`; implementation commit `835c60b`. Strict real-output qualification, claim release, and promotion remain separate. |
| TASK-0240 | Allow assist-mode VASP read-only remote collection without project lease | codex | completed | L2_capability_slice | Separate read-only remote VASP artifact retrieval for ordinary exploratory analysis from controlled project lease, automatic ticket, and remote archive lifecycle | no product run in this slice; source-backed tests and simulated per-file transfer only; no local VASP installation, scheduler submit/cancel/delete, remote temporary archive, overwrite, or scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed in `TEST-0848`: `assist`/`reproducible` VASP analysis now requires explicit artifact names, bypasses project lease and automatic ticket creation, resolves the declared remote workdir/files, transfers each file through guarded `remote_transfer_get`, refuses existing local artifacts, verifies SHA-256, and then parses locally; `controlled` retains the lease, ticket, lifecycle, and archive path. Scientific warnings remain non-blocking and feedback remains non-promoting. Code commits: `1fc7f5d`, `7b43b62`. Readiness: `docs/execution/readiness/TASK-0240.md`. |
| TASK-0241 | Allow assist-mode Gaussian read-only remote collection without project lease | codex | completed | L2_capability_slice | Separate read-only remote Gaussian log retrieval for ordinary exploratory analysis from controlled project lease, automatic ticket, and remote archive lifecycle | no product run in this slice; source-backed tests and simulated per-file transfer only; no local Gaussian installation, scheduler submit/cancel/delete, remote temporary archive, overwrite, or scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed in `TEST-0849`: `assist`/`reproducible` Gaussian analysis bypasses project lease and automatic ticket creation, resolves the declared remote workdir/log, transfers one `.log`/`.out` through guarded `remote_transfer_get`, refuses path escape and local overwrite, verifies SHA-256, and parses only after collection; `controlled` keeps the existing lease, ticket, lifecycle, and archive path. Scientific warnings remain non-blocking and feedback remains non-promoting. Code commits: `5331b50`, `36f2450`. Readiness: `docs/execution/readiness/TASK-0241.md`. |
| TASK-0242 | Allow assist-mode GROMACS read-only collection and bounded analysis without project lease | codex | completed | L2_capability_slice | Separate ordinary exploratory GROMACS artifact recovery and bounded energy/MSD analysis from controlled project lease, automatic ticket, and remote archive lifecycle while keeping cluster execution and hard safety gates | no product run in this slice; source-backed tests and simulated remote transport only; no local GROMACS/OpenMM installation, scheduler submit/cancel/delete, unsafe overwrite, or scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER | Completed in `TEST-0850`: `assist`/`reproducible` GROMACS collection and bounded analysis bypass project lease and automatic ticket creation while retaining remote target/path/resource, sensitive-file, overwrite, transfer-hash, and non-promoting scientific-warning gates; `controlled` keeps lease, ticket, lifecycle, and engine authorization, and submit remains strict. Code commits: `650b5d7`, `83b7add`. Readiness: `docs/execution/readiness/TASK-0242.md`. |
| TASK-0243 | Allow assist-mode short GROMACS cluster submit without full authority chain | codex | completed | L2_capability_slice | Separate one bounded, single-input GROMACS scheduler submit from controlled project lease, automatic ticket, persistent lifecycle, and complete decision authority while retaining target/path/resource/command safety | no product run in this slice; source-backed tests and simulated remote transport only; no local GROMACS/OpenMM installation, no real scheduler submit/cancel/delete/overwrite, no batch submit, and no scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER | Completed in `TEST-0851`: `assist`/`reproducible` may submit one GROMACS `.tpr` job only under one node, at most 16 CPUs, at most 30 minutes, and no extra batch/array controls; the engine keeps target/path/module/executable/input/resource/scheduler checks and returns `authorization.status=not_required` for this bounded path. Project submit skips lease and internal ticket only for this path; `controlled`, over-cap requests, status/collect/analyze authority, cancellation, deletion, overwrite, generic shell, and scientific qualification remain strict or separate. Code commits: `e7c972d`, `f24ba6e`. Readiness: `docs/execution/readiness/TASK-0243.md`. |
| TASK-0244 | Keep assist-mode GROMACS cluster workflow continuous after submit | codex | completed | L2_capability_slice | Remove the remaining full-authority gate from ordinary GROMACS preview, scheduler status, declared artifact collection, and bounded energy/MSD analysis while retaining engine safety checks and controlled-mode governance | no product run in this slice; source-backed tests and simulated remote transport only; no local GROMACS/OpenMM installation, no real scheduler submit/status/collect/analyze, no cancel/delete/overwrite, and no scientific claim | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER | Completed in `TEST-0852`: `assist`/`reproducible` direct GROMACS `preview/status/collect/analyze` calls and tool discovery no longer require the complete decision/lifecycle authority chain; the engine still validates operation, target, path, input, resource, module/executable, output, and selection safety, while `controlled` remains strict. Code commits: `be970c5`, `613a471`. Readiness: `docs/execution/readiness/TASK-0244.md`. |

| Task ID | Title | Owner | Status | Phase | Architecture area | Real compute? | Required ledgers | Notes |
|---|---|---|---|---|---|---|---|---|
| TASK-0245 | Independent cross-platform MCP installation and path resolution | codex | completed | L2_capability_slice | shared runtime paths, explicit remote configuration, project isolation, portable installer | bounded read-only SSH developer validation only; no scientific execution or remote write | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER | Reading: architecture map, execution protocol, security, package boundaries, OSS policy. Readiness: `readiness/TASK-0245.md`. Relocated installation starts without source imports or historical audits; missing remote configuration and source/install project roots are rejected. Verification: TEST-0855. Live Windows installation remains unverified. |
| TASK-0190 | Fail-close MCP engine submission and VASP scientific admission gaps | codex | completed | L2_capability_slice | MCP router scheduler boundary; VASP safe-submit parameter, structure, and constraint gates | no; current-source local fixture tests only; installed-runtime sync deferred until post-merge | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER | Completed in `INIT-0355` / `TEST-0758`: generic `sbatch`/`qsub` submission is blocked before authorization or transport, including quoted executable names; VASP safe-submit now requires decision-backed parameter reasons, structure/POSCAR hash consistency, complete adsorption atom partitions, selective dynamics, and an exact fixed-atom mask. Developer-tool candidate only; no remote action, scientific success, claim release, or promotion. Readiness: `docs/execution/readiness/TASK-0190.md`. |
| TASK-0189 | Authorized yzw three-potential Scheme C prescreen campaign | codex | in_progress | L3_real_compute_or_infra | current-source MCP authorization, yzw runner, operator-owned potential models, screening postprocess | yes; 42 structures x 3 potential models only after fresh authorization and deterministic preflight | TASK_REGISTRY, COMPUTE_RUN_REGISTRY, authorization/execution records | Hard-blocked as of `TEST-0759`: all 11 current tickets are expired and the current source has no MLIP-specific, authorization-bound Slurm submit entrypoint. Historical v3 created one empty campaign directory only: uploaded bytes `0`, submitted jobs `0`, no Slurm allocation. Do not reuse v7 or generic scheduler tools; fresh authorization plus the dedicated entrypoint are required. Outputs remain `mlip_screening`, `publication_ready=false`. Readiness: `docs/execution/readiness/TASK-0189.md`. |
| PROM-T0033 | Qualify Gaussian input, checkpoint, and recovery package | codex | completed | production-promotion / L2_capability_slice | decision-bound Gaussian checkpoint postprocess capability with formal `chkchk`, `formchk`, `newzmat`, and `cubegen` nodes; shared RunnerPort handoff; strict MCP projection | no real side effect; source contracts, fixtures, trusted-readback DTOs, fake runner, and current-source MCP tests only; no local Gaussian installation, installed-runtime sync, SSH/SLURM, remote write, Gaussian execution, durable production store, science, claim, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0357` / `TEST-0760` at `L4 dry_run_integration_validated` / `candidate`. Four deterministic nodes exact-bind typed graph refs, Gaussian final approval, route type/digest, checkpoint/source/artifact policy, resource-envelope digest and output-storage budget, authorization scope, command manifest, trusted staging manifest/readback, remote binding, output role, and runner profile. The sole dispatch path rebuilds an attempt-level ID and runner request with non-caller-controlled current UTC before `RunnerPort.submit`. Core adds only the engine-neutral immutable staging ref type while preserving VASP compatibility. `PROM-T0034` is available for evidence-package work; `PROM-T0035` real qualification and `PROM-T0036` promotion remain separate hard gates. |
| TASK-0207 | Stage CI-NEB continuation topology through the VASP MCP | codex | completed | L2_capability_slice | VASP-owned local continuation topology, content-addressed input manifest, approved-ticket-root local-write gate, and thin MCP staging projection | current-source local fixtures/MCP subprocess plus an independent installed-MCP read-only preview; no Codex config change, project authority write, SSH, remote staging, scheduler submit, VASP, claim, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, INTERFACE_REGISTRY, OSS_REUSE_LEDGER | `INIT-0359` / `TEST-0762` close only the R1 topology slice. It transforms `00/POSCAR`, internal `NN/CONTCAR`, and the final endpoint into a hash-verified `NN/POSCAR` layout; local materialization additionally requires a ticket bound to the configured approved root. The installed copy exposes the read-only preview, but returns no `submission_ref` and cannot submit until a distinct signed authority binding is available. Readiness: `docs/execution/readiness/TASK-0207.md`. |
| TASK-0206 | Deploy and accept the installed VASP production submission path for NEB | codex | in_progress | L3_real_compute_or_infra | signed installed-runtime submission composition; project-bound resolver/state/evidence authority; independently signed immutable staging; request-bound SSH/SLURM and remote job-start manifest verification; authorized NEB execution and image-directory monitoring | yes; local installed-runtime/config/identity writes, project-local authority/evidence writes, SSH, bounded remote staging, SLURM submission/observation, VASP NEB, and artifact collection only after deterministic preflight and an exact authorization packet | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER, COMPUTE_RUN_REGISTRY | In progress from clean pushed `591f258`. Current-source NEB summary/family acceptance now fail closed on incomplete image, POSCAR/force-table count, numbering, reaction-coordinate, configured image-count, or energy-profile evidence (TEST-1097). The production service still requires a verified independent immutable backend or equivalent; same-user directories, chmod/read-only bits, unsigned hashes, logical identity strings, and caller booleans are insufficient. The installed MCP must compose the service automatically from a signed runtime profile without changing Codex config, and all task state/evidence must remain under the explicit calculation project. Scheduler completion, parser success, NEB qualification, scientific conclusions, dependable-upstream use, claim release, and capability promotion remain separate states. Readiness: `docs/execution/readiness/TASK-0206.md`. |
| TASK-0205 | Bind VASP remote execution and persist submission control state | codex | completed | L2_capability_slice | Core request-scoped remote execution and durable submission-state contracts; Ops SQLite state adapter and request-bound SSH/SLURM workdirs; VASP trusted staging/job-start composition | no; current-source contracts, local SQLite, and fake transport/provider tests only; no installed MCP sync, credential or service deployment, SSH, SLURM, remote write, scheduler submit, VASP, science, claim, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER | Completed in `INIT-0354` / `TEST-0757` at the unchanged `L4 dry_run_integration_validated` / `candidate` ceiling. Core now exact-binds one normalized remote POSIX namespace/workdir, staging manifest/readback, authorization, runner, identities and job-start verifier per request and run handle; Saga persists submit intent before the runner and forbids automatic retry after that boundary. Ops supplies atomic SQLite compare-and-set state plus request-bound SSH/SLURM lifecycle workdirs. VASP service v3 reconstructs terminal authority, preserves unknown/misbound job evidence, requires explicit production dependencies, and accepts a job-start result only for the exact request just issued. Independent staging identity, ACL/Object Lock backend, operational durable authority, installed MCP synchronization, SSH/SLURM/job-start acceptance, real NEB, monitoring closure, science, dependable-upstream use and promotion remain separate L3 gates. Readiness: `docs/execution/readiness/TASK-0205.md`. |
| TASK-0204 | Require authority-verified production isolation for VASP submission | codex | completed | L2_capability_slice | Core production-isolation attestation/verification contracts and verifier port, Ops Ed25519 verifier, and fail-closed SubmissionGateV3 admission | no; current-source contracts, verifier adapter, and local tamper tests only; no installed MCP sync, service deployment, credential creation, SSH, SLURM, remote write, scheduler submit, VASP, science, claim, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER | Completed in `INIT-0353` / `TEST-0756` at the unchanged `L4 dry_run_integration_validated` / `candidate` ceiling. A caller-set `production_isolation_verified=True` no longer admits submission; Core exact-binds the signed authority/enforcement/manifest/namespace/staged-readback/authorization/runner/identity/time claims, Ops verifies only configured Ed25519 public keys, and VASP requires an injected verification decision before `runner.submit()`. Missing, rejected, malformed, exceptional, expired, tampered, or misbound evidence fails closed with zero runner calls. Local staging remains explicitly non-production. A separately authorized L3 task must still deploy an independent service identity plus ACL/object-lock-equivalent backend, bind the remote workdir, and perform SSH/SLURM/job-start acceptance before any NEB submission. Readiness: `docs/execution/readiness/TASK-0204.md`. |
| TASK-0203 | Synchronize and accept installed task-ref NEB qualification | codex | completed | L3_real_compute_or_infra | unified Codex-host structure-review/NEB qualification runtime, thin VASP MCP projection, signed installed-runtime update, and official protocol acceptance | authorized local independent MCP source/config update, signing-identity reuse, project-local acceptance writes, and fresh-process calls only; no Codex config update, model API, VASP, SSH, SLURM, remote write, scheduler submit, science, claim, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, COMPUTE_RUN_REGISTRY | Completed in `INIT-0352` / `TEST-0755` without maturity or dependable-upstream promotion. Attempts v1-v5 remain preserved as fail-closed evidence for periodic OVITO wrapping, timeout, persisted path-evidence hash, persisted/domain identity, and direct MCP discovery-payload defects. Authorization `auth.task-0203-neb-qualification-workstation-20260727-v6` at source `bf708cab` produced byte-identical preflight `ef622f41...`, manifest `8061ddb3...`, signed config `389735b0...`, and acceptance `3fb5c1e8...`. A fresh official SDK process discovered 53 VASP tools and called `vasp_neb_qualify_project(project_root, task_ref)`; exact files produced a historical `internal_review_candidate`, while same-size `01/OSZICAR` drift produced `neb_file_hash_mismatch` and intentionally left the latest authoritative index `blocked`. Read-only closeout verified 357 manifest files, 169 current-source projections, 97 signed records, 388 CAS files, 11 qualification file refs, and unchanged Codex config/signing identity. Real/repeated NEB, production isolation, remote execution/monitoring, scheduler authority, science, claims, dependable-upstream use, and promotion remain separate hard gates. Readiness: `docs/execution/readiness/TASK-0203.md`. |
| TASK-0202 | Assemble authoritative project-local NEB qualification evidence | codex | completed | L2_capability_slice | VASP-owned full-artifact project adapter and task-ref-only qualification service over the existing signed project SQLite/CAS store | no real compute; source tests and disposable project-local store writes only; no installed MCP sync, model API, VASP, SSH, SLURM, remote write, scheduler submit, science, claim, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER | Completed in `INIT-0351` / `TEST-0754` at `L5 local_real_execution_validated` / `candidate` for automatic project-local assembly only. A signed current context resolved by `task_ref` now confines and hashes every required INCAR/POSCAR/CONTCAR/OSZICAR/OUTCAR, analyzes the complete ordered path with pymatgen `NEBAnalysis`, binds the current signed structure-review receipt/path evidence, writes and byte-verifies all artifacts, persists evidence/request/qualification/result objects, and reconstructs the latest deterministic result. Missing/extra/reordered images, symlinks/path escape, byte/stat drift, CAS mismatch, stale/current-review drift, binding drift, and unexpected assembly failures fail closed. Installed synchronization, production isolation, real/repeated NEB execution, monitoring closure, scientific conclusions, dependable-upstream use, and capability promotion remain separate hard gates. Readiness: `docs/execution/readiness/TASK-0202.md`. |
| TASK-0201 | Expose, synchronize, and accept installed Chem MCP NEB barrier qualification | codex | completed | L3_real_compute_or_infra | thin `chem-vasp` projection of `IF-0174`, independent installed-source snapshot update, and official MCP protocol acceptance | authorized local MCP install update/fresh-process acceptance and task-record writes only; no Codex config update, VASP, SSH, SLURM, remote write, scheduler submit, model API, science, claim, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, COMPUTE_RUN_REGISTRY | Completed in `INIT-0350` / `TEST-0753` without maturity promotion. Source commit `c976566` and authorization `auth.task-0201-neb-barrier-mcp-workstation-20260727-v1` produced byte-identical preflight `2f7caa4a...`, installed manifest `8dbdeb65...`, and acceptance `1c0a771b...`. All 342 installed files matched the manifest, 312 source projections matched current source, and 30 wrappers were independently generated. A fresh official-SDK router listed and called `vasp_neb_qualify_barrier`; the exact request reached only `internal_review_candidate`, while reissued backend-energy drift returned router/gate `blocked`. Codex config remained SHA-256 `eee693b4...`. Automatic authoritative evidence assembly, real NEB execution, production isolation, science, claims, dependable-upstream use, and promotion remain separate gates. Readiness: `docs/execution/readiness/TASK-0201.md`. |
| TASK-0200 | Add fail-closed VASP NEB barrier qualification | codex | completed | L2_capability_slice | versioned NEB input/profile binding, parsed-image/path/visual-review evidence binding, discrete barrier analysis, and internal-review-only qualification gate | no; pure contracts and fixture/local integration only, with no installed MCP sync, VASP, SSH, SLURM, remote/store write, claim release, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER | Completed in `INIT-0349` / `TEST-0752` at `L4 dry_run_integration_validated` / `candidate`. The evaluator fails closed unless ordered parser observations, exact input/profile evidence, deterministic path evidence, a current passing structure-review binding, independent full-artifact backend analysis, and the version-matched path-quality gate all agree. It reports only a discrete maximum-image barrier at an internal-review-candidate ceiling; installed MCP synchronization, authoritative provider/store resolution, real VASP/SSH/SLURM NEB, interpolated saddle analysis, scientific success, claims, shared production, and promotion remain separate hard gates. Readiness: `docs/execution/readiness/TASK-0200.md`. |
| PROM-T0032 | Promote or block VASP production chain | codex | completed | production-promotion | independent bounded promotion review for authorized VASP final-input materialization and product evidence | no; registry-only review over preserved PROM-T0029/PROM-T0031 evidence, with no VASP, SSH, SLURM, remote/store write, claim release, or production action | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0348` / `TEST-0751`. Direct audit matched v7 manifest/audit sidecars and all ten retained objects. `PROM-T0032-001/002` promote only `IF-0157` and `IF-0158` to bounded internal use for fresh-ticket, exact-binding Si-relax qualification mechanics. General VASP systems/task families, NEB barriers, persistent authority/stores, recovery, sustained monitoring, scientific success, claims, external release, and `promoted_production` remain blocked. Readiness: `docs/execution/readiness/PROM-T0032.md`. |
| TASK-0199 | Synchronize and accept installed Chem MCP ordered NEB review | codex | completed | L3_real_compute_or_infra | task-scoped independent MCP update; ordered NEB automatic lifecycle, dual-render, signed project-local evidence, and fresh installed-runtime replay | authorized local install update, render, SQLite/CAS writes, signing-identity reuse, and MCP restart only; no Codex config update, model API, VASP, SSH, SLURM, remote write, scheduler submit, science, claims, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, RISK_REGISTER, COMPUTE_RUN_REGISTRY | Completed in `INIT-0347` / `TEST-0750` at the existing `L5 local_real_execution_validated` / `candidate` ceiling, now including installed ordered-NEB local geometry review. v1-v4 failures and the successful v5 pre-format acceptance are preserved; format-clean v6 synchronized 153 source-snapshot files without a source bridge, accepted ordered `00/01/02` initial/internal/final images, six image receipts, two path receipts, 40 artifact refs, signed project-local SQLite/CAS replay, and fresh-process MCP prepare/finalize. Codex config and the signing identity remained unchanged; the final receipt is non-authorizing `fail`. No barrier qualification, production isolation, model API, VASP, SSH, SLURM, remote write, scheduler submit, science, claims, dependable-upstream use, or promotion. Readiness: `docs/execution/readiness/TASK-0199.md`. |
| TASK-0198 | Enable ordered multi-image VASP NEB structure review | codex | completed | L2_capability_slice | Core ordered structure-image contract; VASP NEB candidate lifecycle, authority resolution, path rules, dual rendering, and review evidence | no; source, fixture, and controlled local render evidence only | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER | Completed in `INIT-0346` / `TEST-0749` at `L4 dry_run_integration_validated` / `candidate`: only a continuous unique initial/internal/final image sequence is admitted; every image binds actual bytes and canonical semantics; deterministic checks reject identity/species/lattice/PBC/constraint drift, duplicates, unsafe adjacent jumps, and missing/reordered/drifting path evidence. Both existing independent backends render every image and aggregate path contact sheets. The preparation packet, final receipt, replay document, and stale consumer bind the same persisted path evidence. Controlled local evidence produced six per-image and two path receipts plus 40 artifact refs with zero model API, VASP, SSH, SLURM, remote-write, or scheduler calls. Installed-runtime synchronization, barrier qualification, production isolation, science, claims, dependable-upstream use, and capability promotion remain separate blocked boundaries. Readiness: `docs/execution/readiness/TASK-0198.md`. |
| TASK-0197 | Automate authority-resolved VASP candidate structure review | codex | completed | L2_capability_slice | trusted task/profile resolution, candidate lifecycle review trigger, stale requeue, and manual/pre-submit service equivalence | authorized v8 installed-runtime update and project-local acceptance added after source completion; no external or compute side effect | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER | Completed in `INIT-0344` / `TEST-0747` as source automatic lifecycle evidence, then synchronized and accepted in the independent installed MCP by `INIT-0345` / `TEST-0748`: admitted TaskCenter/Campaign decisions derive generic/slab/adsorption/defect review profiles; candidate identity comes from actual file bytes; signed project-local task context/current lifecycle state survives reconstruction; compare-and-set prevents stale replacement; final receipts write back automatically. No background consumer or candidate-trigger MCP tool exists because the trusted candidate-materialization boundary calls the lifecycle directly. At this task's closure NEB failed closed pending an ordered multi-image contract; `TASK-0198` now closes that gap in current source only, without synchronizing the installed runtime. No production isolation, external model API, VASP, SSH, SLURM, remote write, scheduler submit, science, claims, dependable-upstream use or capability promotion. Readiness: `docs/execution/readiness/TASK-0197.md`. |
| TASK-0196 | Install and accept the portable Codex-hosted VASP structure-review runtime | codex | completed | L3_real_compute_or_infra | configurable independent MCP install root, `codex.host`, dedicated signing identity, explicit `project_root`, and project-local signed SQLite/CAS evidence | authorized local install, render, project-store, and Codex-host review only with `model_api_requests=0`; no SSH, SLURM, VASP, remote write, scheduler submit, science, or promotion | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, EXTERNAL_DEPENDENCY_REGISTRY, OSS_REUSE_LEDGER, COMPUTE_RUN_REGISTRY | Completed in `INIT-0343` / `TEST-0746`, with installed automatic lifecycle qualification in `INIT-0345` / `TEST-0748`. Fresh v13/v2 proved immutable same-project CAS reuse, three signed reviews and a non-authorizing final `fail`. Workstation v4-v6 established controlled source synchronization. V7 synchronized `c22a1fc` but its automatic acceptance failed on a duplicate immutable logical-ref binding and remains preserved; v8 synchronized fix `c818bac`, passed automatic candidate preparation/finalization/reconstruction and fresh-process MCP acceptance, matched 309 source-backed plus 30 installer-generated manifest files with zero installed mismatches, and produced 55 project-local signed objects. The signing key was reused, the real Codex config SHA-256 stayed `2d2a920f...` with update false, and model/API, VASP, SSH, SLURM, remote, scheduler, science and promotion counts stayed zero. B-drive paths are tool dependencies only; task inputs and all authority/evidence derive from explicit `project_root`. Readiness: `docs/execution/readiness/TASK-0196.md`. |
| TASK-0195 | Add signed durable authority and evidence storage for VASP structure review | codex | completed | L2_capability_slice | Ops-owned DPAPI-protected Ed25519 identity, signed project-local CAS evidence, SQLite authority index, immutable content reuse, and retention policy | source tests plus authorized disposable installed-project writes under TASK-0196; no shared production store | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, EXTERNAL_DEPENDENCY_REGISTRY, OSS_REUSE_LEDGER | Review receipts, signatures, and hashes are permanent; raw structure inputs and rendered images receive a configurable one-year retention date. Repeated tasks reuse identical project CAS objects while each preparation preserves its own usage provenance. Readiness: `docs/execution/readiness/TASK-0195.md`. |
| TASK-0194 | Add the official VASP structure-review factory and GPT multimodal reviewers | codex | completed | L2_capability_slice | VASP production request/backend adapters, default Codex-hosted three-role review, optional OpenAI Responses adapter, and MCP composition root | source and installed local validation only; no external model API, remote, scheduler, or VASP side effect | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, EXTERNAL_DEPENDENCY_REGISTRY, OSS_REUSE_LEDGER | Default provider is `codex.host` with pinned model `gpt-5.6-sol`; it uses the calling Codex session and requires no separately deployed model or API credential. The optional OpenAI adapter remains strict (`store=false`, original-detail images, isolated roles, schema/hash/refusal checks) when explicitly selected. Readiness: `docs/execution/readiness/TASK-0194.md`. |
| TASK-0193 | Enforce immutable VASP staging and submission control v3 | codex | completed | L2_capability_slice | Core final-input/submission contracts; VASP staging and single submission service; MCP delegation | no; local contract and control-flow evidence only | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER | Completed as an `L4 dry_run_integration_validated` / `candidate` in `INIT-0342` / `TEST-0745`: resolver-backed review consumption, exact four-file candidate bindings, post-stage V3 admission, content-addressed exclusive local staging with tamper detection, immutable Saga gate/job bindings, same-service non-retry replay with malformed-result job-ID preservation, one VASP submission service, and fail-closed locator/ref-only MCP delegation. TASK-0195/0196 now provide signed project-local review evidence, but it is not promoted as a dependable production pre-submit authority. Local staging still lacks production isolation and result replay is not durable/cross-instance atomic, so the real runner path remains blocked. No production service identity/ACL, durable Saga/result state, SSH, SLURM, remote write, scheduler submit, job-start verification, scientific success, dependable-upstream use, claim release, or promotion. Readiness: `docs/execution/readiness/TASK-0193.md`; external queue: `TASK-015-vasp-004` / `SLICE-VASP-004`. |
| TASK-0192 | Implement VASP periodic-structure dual-render review | codex | completed | L2_capability_slice | VASP raw parser/render adapters, task-family rules, review service, and thin manual MCP adapter | no; controlled local artifacts only | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY when dependencies change | Completed as an `L4 dry_run_integration_validated` / `candidate` in `INIT-0341` / `TEST-0744`: independent OVITO/Tachyon and ASE/PyVista/VTK raw chains, pymatgen semantic cross-check, fixed four-view artifacts, typed service evidence readback, three reviewer roles, Core-only reduction, and configured/unconfigured source-backed MCP behavior. Real local contact sheets were visually reviewed. Durable authority/store, a production reviewer provider, and a default production service factory remain absent; no submit, remote mutation, scientific success, dependable-upstream use, claim release, or promotion. Readiness: `docs/execution/readiness/TASK-0192.md`; external queue: `TASK-014-vasp-003` / `SLICE-VASP-003`. |
| TASK-0191 | Implement authority-backed structure-review core contract | codex | completed | L2_capability_slice | Core structure-review authority/evidence contracts, deterministic reducer, and receipt consumer | no; P0 pure contracts and fixtures only | TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, ADR/DECISION_LOG | Completed as a fixture-validated candidate in `INIT-0340` / `TEST-0743`. No renderer, file/network/model/store side effect, materialization, submit, scientific success, claim release, dependable-upstream promotion, or capability promotion. Readiness: `docs/execution/readiness/TASK-0191.md`; external queue: `TASK-013-core-004`. |
| TASK-0188 | Repair adversarial authority, concurrency, scientific-gate, and evidence-integrity defects | codex | completed | L2_capability_slice | core lease/submission/Saga/installed-runtime contracts; ops Redis adapters; knowledge claim authority; VASP scientific gates; prior evidence correction | no; local fail-closed tests and append-only record corrections only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER, COMPUTE_RUN_REGISTRY, production closure matrix, affected authorization records | Completed locally in INIT-0339 with TEST-0742. Invalid evidence is retained and explicitly superseded; no promotion or real side effect. Readiness: `docs/execution/readiness/TASK-0188.md`; plan: `docs/superpowers/plans/2026-07-21-adversarial-authority-remediation.md`. |
| TASK-0187 | Product SshSlurmRunner marker on idle yzw-cluster | codex | blocked | L3_real_compute_or_infra | product runner submit/poll marker job | invalid evidence; job 41653 remains an observation only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPUTE_RUN_REGISTRY | Invalidated by TASK-0188: remote discovery/directory side effects preceded the in-memory ticket and required authorization fields/events are absent. Independent PROM-T0023 runner evidence remains valid. |
| TASK-0186 | Durable evidence package and claim_ready path for job 41644 | codex | blocked | L2_capability_slice | local artifact store package + claim authority | no new remote mutation; evidence derived from invalid TASK-0183 run | TASK_LOG, PR_LEDGER, TEST_EVIDENCE | Invalidated by TASK-0188: source output records `external_release_performed=true` while TEST-0740/matrix claimed release blocked; pure qualification is not release authority. |
| TASK-0185 | Production-grade 37-item MCP closure matrix, MCP tool parity, job 41644 science/claim bind | codex | blocked | L2_capability_slice | production closure matrix; installed parity; job 41644 bind | no new remote mutation; evidence claims invalidated | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY (refs), design matrix | Invalidated by TASK-0188: alias retirement and parity checks were incomplete, and job 41644 bindings inherit TASK-0183's invalid authorization timeline. |
| TASK-0184 | Shared-production PostgreSQL/Redis promotion review | codex | completed | L2_capability_slice | registry-only promotion review for IF-0164 and IF-0165 | no; no containers or adapter edits | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY | Historical review completed in INIT-0336 with TEST-0738. TASK-0188 retains IF-0164 PostgreSQL internal approval but invalidates TASK-0184-002 and returns IF-0165 Redis to candidate; shared-production remains denied. |
| TASK-0183 | Minimal authorized real VASP Si relax on idle node | codex | blocked | L3_real_compute_or_infra | attempted authorized Si relax smoke | yes; job 41644 observation preserved but authorization invalid | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPUTE_RUN_REGISTRY, authorization/execution records | Invalidated by TASK-0188: side effects began at 14:14:47 and sbatch ran at 14:15 before the authorization record's 14:25 creation time. Not authorized-real evidence. |
| TASK-0181 | Authorized yzw-cluster read-only SSH smoke | codex | completed | L3_real_compute_or_infra | read-only hostname/sinfo/squeue on yzw-cluster | yes; OpenSSH read-only only under fresh authorization; no sbatch/mutation | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPUTE_RUN_REGISTRY, authorization/execution records | Completed in INIT-0333 with TEST-0735. Markers TASK0181_HOSTNAME_OK/SINFO_OK/SQUEUE_OK/READONLY_SMOKE_OK. No job submission or remote mutation. |
| TASK-0180 | Sync installed Chem MCP runtime and source freshness smoke | codex | completed | L2_capability_slice | install_local_codex_mcp without config mutation; source/installed file hash match; installed_runtime freshness/heartbeat contracts | no remote cluster | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, authorization-free local install sync | Completed in INIT-0332 with TEST-0734. Installed runtime synced; chem_mcp_server.py/shared match source; freshness match; heartbeat aligned. config_updated=false. |
| TASK-0179 | Build installed MCP freshness and automation heartbeat contracts v1 | codex | completed | L2_capability_slice | source-vs-installed catalog freshness, alias retirement, ledger-aligned automation heartbeat | no live cluster | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in INIT-0331 with TEST-0733 (2 passed). Adds chem_compute_core.installed_runtime.v1. Live yzw-cluster smoke and minimal real VASP remain separately authorized residual WP-11 gates. |
| TASK-0178 | Build durable claim qualification tiers and release authority v1 | codex | completed | L2_capability_slice | screening/CI_NEB/static/claim_ready tiers and durable package-bound claim release | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in INIT-0330 with TEST-0732 (2 passed). Adds chem_compute_knowledge.claim_authority.v1. Scheduler/parser success cannot fabricate release; durable evidence package hash is mandatory. |
| TASK-0177 | Build versioned VASP scientific gates v1 | codex | completed | L2_capability_slice | magnetism/topology/path-quality/static-settings/system-quality gates under method profiles | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in INIT-0329 with TEST-0731 (2 passed). Adds chem_compute_vasp.scientific_gates.v1. Gates bind profile version/hash, emit blockers and ceilings, and never grant scientific_success or claim release. |
| TASK-0176 | Build atomic submission gate and recoverable submit saga v1 | codex | completed | L2_capability_slice | core submission gate + saga contracts and in-memory saga store; real scheduler acceptance split to later authorized task | no; current-source pure and in-memory tests only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in INIT-0328 with TEST-0730 (6 passed). Adds chem_compute_core.submission_gate.v1 and submission_saga.v1: one decision binds resources/duplicate/parent/structure/restart/script/input hashes/authorization/profile/fencing; saga is profile-bound and idempotent through admit/stage/upload/submit/bind/evidence with compensation. No real scheduler mutation, science, claims, or promotion. |
| TASK-0175 | Validate Redis fenced lease authority on isolated real runtime | codex | completed | L3_real_compute_or_infra | historical isolated Redis v1 run for IF-0165 and capability.campaign.redis_fenced_lease | yes; final v1 loopback-only Docker Redis 7 under exact authorization; no shared/remote Redis | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPUTE_RUN_REGISTRY, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER, authorization/execution records | Historical run completed in INIT-0327 with TEST-0729, but TASK-0188 invalidates its acceptance use: the race assertion permitted two winners and did not cover collision-free keys or atomic v2 history/rate limiting. Ping/restart/cleanup observations remain retained; fresh authorized v2 acceptance is required. |
| TASK-0174 | Build Redis fenced lease, snapshot history, stall, and warning-notification contracts v1 | codex | completed | L2_capability_slice | historical v1 core fencing/lease/trend/notification contracts plus in-memory store | no; current-source pure and in-memory store tests only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Historical v1 task completed in `INIT-0326` with `TEST-0728`. TASK-0188 supersedes its owner-release and provider-atomicity semantics with `chem_compute_core.fenced_lease.v2`; current capability evidence is local candidate-only pending fresh real Redis validation. |
| TASK-0173 | Validate PostgreSQL campaign ledger authority on isolated real runtime | codex | completed | L3_real_compute_or_infra | isolated PostgreSQL acceptance for `IF-0164` and `capability.campaign.postgresql_ledger_authority` | yes; final v3 loopback-only Docker PostgreSQL 18.4 under fresh exact authorization; preserved v1/v2 failures; no shared/remote database | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPUTE_RUN_REGISTRY, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, OSS_REUSE_LEDGER, authorization/execution records | Completed in `INIT-0325` with `TEST-0727`. Final v3 preflight sha256 `c20b429a1bdd39e037b2750023139fdc551fef711afcc528466e041f64daee71` and final audit sha256 `38e64bbceea8c6327165797a6c18f14ffa24f199c4e65551e49201aa5afe211c` prove migration target 2, append-only UPDATE/DELETE refusal, concurrent register idempotency, same-version authorize conflict, transaction rollback, fresh-client event rebuild, migration target 0, credential redaction, resource bounds, and exact cleanup on profile `campaign-ledger.postgresql.task-0173-v3`. Preserved v1 (missing `qdrant_client`) and v2 (`NameError` in race setup) remain non-acceptance evidence. Success is isolated-provider validation only: no Redis, scheduler, installed MCP, science, claim release, shared production, or capability promotion. |
| TASK-0172 | Build PostgreSQL campaign ledger authority v1 | codex | completed | L2_capability_slice | core campaign-ledger contract plus ops PostgreSQL append-only transition events, current projection, replay, lineage, and active-task query | no; current-source pure/stateful-fake PostgreSQL tests only, with isolated authorized PostgreSQL acceptance split to TASK-0173 | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, DECISION_LOG | Completed in `INIT-0324` with `TEST-0726` (`42 passed, 1 skipped`) and `IF-0164`, closing only the current-source code/contract half of WP-06. The operational lifecycle is monotonic from `registered` through `parsed`, with terminal `failed`/`cancelled`; every advance validates the exact prior event, aggregate version, idempotency, append-only refs, parent lineage, and action-specific authorization/input/runner/submission/job/output/parser evidence. PostgreSQL writes use one authorized event-plus-projection transaction; corrupt projection/replay/event-chain/active-state data fail through safe receipts or typed sanitized reads rather than appearing missing. Real PostgreSQL trigger/locking/concurrency/restart/rollback behavior remains TASK-0173, so WP-06 and audit items 19/21/22/29 remain partial. `qualified`, `claim_released`, submission permission, scientific success, Redis fencing, installed MCP parity, and capability promotion remain forbidden; see `docs/execution/readiness/TASK-0172.md`. |
| TASK-0171 | Build remote VASP/NEB parser chain v1 | codex | completed | L2_capability_slice | `chem_compute_vasp` structured parser observations plus current-source MCP remote snapshot replay and strict remote POSIX routing | no; current-source local snapshot/fixture/source-backed tests only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, DECISION_LOG | `TEST-0725` and `IF-0163` close WP-05 for current repository source. One opt-in bounded WP-04 snapshot is exact-bound to target plus a trusted resolved `vasp_workdir` without localizing `remote_workdir`; each image emits ionic step, final energy, final complete force-block maximum, required-accuracy/fatal observations, representation fingerprints, and complete finite local moments where present. Representation fingerprints do not establish physical equivalence or satisfy a scientific gate. Missing/truncated evidence stays partial or unknown. Focused `74`, Ruff/format, compile, focused Mypy, repository contracts, diff audit, and specification/code-quality re-reviews pass. Magnetism qualification, reaction topology, path quality, scientific convergence, barrier/claim readiness, installed/live parity, submission admission, and real infrastructure remain forbidden; see `docs/execution/readiness/TASK-0171.md` and `docs/superpowers/plans/2026-07-20-remote-vasp-neb-parser-chain.md`. |
| TASK-0170 | Build atomic Slurm/VASP monitor snapshot v1 | codex | completed | L2_capability_slice | core monitor-observation contract plus one current-source remote-cluster snapshot tool and VASP lifecycle projection | no; current-source pure/fixture/source-backed tests only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER, DECISION_LOG | `TEST-0724` closes WP-04 for current repository source: immutable `chem_compute_core.monitor_snapshot.v1`, one bounded `remote_vasp_monitor_snapshot` transport batch, canonical job/error and named node-resource projections, bounded progress/logs, classified warnings/fatals, monitor-only NEB image discovery, and one-call VASP lifecycle projection. Legacy scheduler/progress fixtures fail closed unless replaced by a framed snapshot fixture. This does not claim scheduler transaction isolation, installed/live parity, per-image energy/force/convergence parsing, durable campaign state, authorization changes, science, claim release, or promotion; see `docs/execution/readiness/TASK-0170.md`. |
| TASK-0169 | Add canonical transport and path-observation receipt v1 | codex | completed | L2_capability_slice | core transport/path observation contract plus current-source MCP local, SSH, tail, snapshot, VASP progress, and parser-input projections | no; current-source local/mocked fixtures only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in `INIT-0321` with `TEST-0723`. `chem_compute_core.transport_observation.v1` now separates execution location, transport, target, client workdir, requested/resolved path, path domain, local materialization, missing policy, and failure. Current-source local/SSH subprocesses, guarded tail, VASP progress, remote snapshot, and local VASP parser adapters project the contract. `report` missing no longer fails the observation, `required` missing blocks, failed transport stays failed, and Windows local parsers refuse `/home/...` before `Path.resolve()`. No live SSH/Slurm, installed MCP, authorization change, durable state, science, claim release, or promotion evidence is claimed. |
| TASK-0168 | Establish canonical MCP discovery and invocation contract v1 | codex | completed | L2_capability_slice | project-owned developer MCP discovery, strict schemas, alias resolution, invocation status, and sanitized error contract across direct SDK and compute router paths | no; current-source stdio/direct tests only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0320` with `TEST-0722`. One shared `ToolSpec` now owns strict discovery metadata; direct SDK and router calls share fail-before-execute Draft 2020-12 validation and sanitized `chem.mcp.error.v1`; router results use `chem.mcp.discovery.v1` / `chem.mcp.invocation.v1`; domain `BLOCK` remains distinct from invocation failure; all eight accepted historical alias forms are declared deprecated metadata; current-source callers are migrated. Installed runtime, Codex restart, SSH/Slurm, durable state, science, claims, and promotion remain blocked. |
| TASK-0156 | Close MCP remote-read and authorization remediation | codex | completed | L2_capability_slice | current-source MCP remote-read policy, exact file-ticket admission, preauthorized stage/collect capability propagation, bounded transport cleanup, and Slurm full-idle classification | no; local fixture/current-source tests only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, INTERFACE_REGISTRY, RISK_REGISTER | Readiness: existing ticket, router, transfer, snapshot, and node-status abstractions were sufficient; no capability promotion or real infrastructure action was admitted. Acceptance completed locally: inline tickets and generic remote-read transfer directions are rejected; requested and resolved remote paths, sensitive descendants, symlinks, VASP artifact names, and temporary archives are guarded; VASP/Gaussian stage preserves one compatible wildcard admission before mutation; the hash collector carries an internal scoped capability; sensitive POTCAR data remains metadata-only; exact Slurm `idle` CPU tuples are required; process groups are reaped on timeout/overflow. `TEST-0721` records current-source validation. No installed-runtime, SSH, Slurm, remote-write, scientific, claim-release, or promotion evidence is claimed. |
| PROM-T0031 | Run authorized VASP qualification on idle resources | codex | completed | production-promotion | current-source shared runner, VASP parser/qualification, task-scoped versioned method profile, and durable artifact/provenance/evidence composition | yes; preserved v1-v6 admission, queue, parser, runbook, and audit-harness failures plus final v7 job `41546` on `cn5/64cores`, 48 CPUs, elapsed `00:00:08`, exact source-backed stage/collect, and local B-drive evidence writes | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE, COMPUTE_RUN_REGISTRY, authorization/execution records | Completed in `INIT-0318` with `TEST-0720`. A real six-column OUTCAR row exposed and fixed the parser's seven-column assumption. The task-scoped `vasp.si.relax.required-accuracy-qualification@2` profile changes only `NSW=1` to `NSW=2`, with original and materialized hashes separately authorized; it is not a global scientific default. Final v7 used two byte-identical preflights (`db4af5b474c128a2542fd265e4e1f42299d38f5554df9edb977e43dd2869ec4d`), Slurm `COMPLETED`/`0:0`, ten durable artifact readbacks, provenance/evidence integrity, and blocker-free parser/convergence/analysis/product gates. Manifest sha256=`60a75551cc9de00dc2bb86c20a21a022e702223c61e5ea525048b24ae7d30dbd`; audit sha256=`77131e8dab61cabc3a6ecd7b4e91f33ba2a8cb5af4a669c269c11573908850c7`. Result is only `PASS_internal_review_candidate`; scientific success, publication readiness, claim release, and capability promotion remain false. `PROM-T0032` is the independent promotion gate. |
| PROM-T0030 | Build VASP product-level evidence package | codex | completed | production-promotion | versioned VASP result-evidence qualification and shared durable-store composition | no; contract and isolated temporary-store integration only; no VASP executable, RunnerPort, SSH/Slurm, remote/shared write, claim release, or promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0317` with `TEST-0719`. `chem_compute_vasp.product_evidence.v1` exact-binds materialized inputs, runner/scheduler/collection refs, ten durable artifact readbacks, parser/version evidence, reference state, method profile, convergence, analysis gates, authorization receipts, result package, provenance graph, and evidence document. The ceiling is derived: complete authorized-real evidence permits internal review only; missing/replay/failed/mismatched evidence remains science-blocked at engineering level. Shared ops stores round-trip the package without engine-owned persistence. Real VASP execution, scientific acceptance, claim release, and promotion remain PROM-T0031/PROM-T0032. |
| PROM-T0028 | Promote storage adapter readiness | codex | completed | production-promotion | bounded promotion review for PostgreSQL metadata, retained S3/MinIO artifact, and Qdrant vector adapters | no; registry-only promotion decision over preserved evidence; no database/object/vector write, service/container, credential access, remote action, science, claim release, or production deployment | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0315` with `TEST-0716`. `PROM-T0028-001` to `PROM-T0028-003` move only the exact PostgreSQL, retained S3/MinIO, and Qdrant interfaces from `authorized_real_validated` / `candidate` to `promoted_internal` / `internal`. Approved downstream use always requires a fresh task-specific ticket, exact registered profile/namespace, bounded resources, source/artifact or migration/version bindings, and an adapter-specific rollback/rebuild plan. Shared verified TLS, least privilege/rotation, HA/failover/replication, load, backup/restore, monitoring, durable cross-process authority, production migration/data, cross-store consistency/recovery, Qdrant embedding/semantic quality, scientific truth, automatic artifact or claim release, direct engine clients, and `promoted_production` are explicitly blocked. Bounded `GAP-014` and `PROM-P007` close; independent `PROM-T0029`, `PROM-T0033`, `PROM-T0037`, and `PROM-T0041` become available under their own hard gates. |
| PROM-T0029 | Authorize and materialize final VASP inputs | codex | completed | production-promotion | VASP-owned ticket-gated local materialization of explicit POSCAR/INCAR/KPOINTS and safe POTCAR manifest bytes | yes; final v2 used two deterministic no-side-effect preflights and one authorized local B-drive namespace with four-file hash readback; no VASP executable, scheduler, SSH/Slurm, network, durable store, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE, COMPUTE_RUN_REGISTRY, authorization/execution records | Completed in `INIT-0316` with `TEST-0717`/`TEST-0718` and implementation commit `b9dc349`. The first v1 write is preserved as temporally invalid preliminary evidence; final v2 binds a ticket created before the fixed admission time, revalidates ResearchDecisionPackage, method/model/parameter, structure/reference, and method-profile bindings, validates POTCAR policy evidence and manifest shape without content access, and performs an atomic fresh-namespace write with exact readback hashes. The closeout also fixes file-loaded `tools/verify_repo_contracts.py` so it can load the PowerShell safety checker without ambient `PYTHONPATH`. The capability is candidate internal downstream input only; product evidence persistence, VASP qualification, scientific acceptance, claim release, and production promotion remain `PROM-T0030` to `PROM-T0032`. |
| PROM-T0027 | Add production vector-index rebuild and rollback profile | codex | completed | production-promotion | core-owned vector profile/rebuild/rollback contracts, knowledge-compatible local exports, and ops-owned authorized Qdrant adapter with source/artifact trace evidence | yes; preserved isolated Qdrant v1/v2 failures, one zero-write v3 probe, and one fresh loopback v3 acceptance; no shared production data, database/object-store mutation, queue consumer, runner, science, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE, COMPUTE_RUN_REGISTRY, authorization/execution records | Completed in `INIT-0314` with `TEST-0715`. Core adds `chem_compute_core.vector_index.v1` with explicit distance, credential-free endpoint, `SecretRef`, bounded rebuild, snapshot, rollback-plan, and receipt contracts while knowledge preserves its public local JSONL surface. Ops adopts official `qdrant-client 1.18.0` and `zstandard 0.25.0`, refuses before secret/client access, uses hash-derived physical collections and atomic aliases, verifies point/source/artifact/vector readback, treats exact replay as unchanged, snapshots the prior collection, restores it, and deletes only the replacement. V1 stopped before collection creation on the initial existence path; v2 stopped before collection creation on a partial shared zstandard install; both cleaned and remain failure evidence. V3 bound stable preflight sha256 `9ce8fa63c902edcca8f7de86f9ed4b6fa00f8a65e632dc9deb2e2487f16774ef`, passed real integration with four receipts, one snapshot, exact rollback, zero secrets/listeners/containers/volumes, and final audit sha256 `d176a2b96de6fdc7932cd86bbd32cfc3e21dc16f351c60f3d1222eac054fdf11`. Capability reaches `L5 local_real_execution_validated` / `internal` only through `PROM-T0028-003`; shared TLS/HA/backups/monitoring, durable authority, production embeddings/data, semantic quality, cross-store recovery, claims, and production promotion remain blocked. `PROM-T0029`, `PROM-T0033`, `PROM-T0037`, and `PROM-T0041` are now independently available. |
| PROM-T0026 | Add production object-store retention and rollback profile | codex | completed | production-promotion | core credential-free MinIO/S3 object-store profile plus ops-owned authorized adapter, retention, checksum, delete refusal, and rollback evidence | yes; isolated loopback MinIO v1 failure plus fresh v2 acceptance under separate authorizations; no shared production data, vector store, queue consumer, runner, science, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE, COMPUTE_RUN_REGISTRY, authorization/execution records | Completed in `INIT-0313` with `TEST-0714`. Core extends `chem_compute_core.artifact_store.v1` with credential-free S3/MinIO profile, exact version IDs, GOVERNANCE retention, and rollback receipts; ops adopts official `boto3 1.43.51`, refuses before secret/client access, writes and reads checksum-bound object/manifest versions, verifies retention, denies rollback without bypass, and deletes only exact authorized versions. V1 proved MinIO returns `InvalidRequest` for the required no-bypass refusal and exposed a post-cleanup audit-order defect; its two versions were removed and failure evidence preserved. Fresh v2 used stable preflight sha256 `46ba567fdc3b52e0f8d463f9c566ccb96ad27908023d21a052fa52ba6f0131de`, passed real integration, produced four authorization receipts, removed both versions and the bucket, left zero credentials/containers/ports/volumes, and has final audit sha256 `516a4c8dcadb0ada57d3f74dde5c2870cd649e812e00da5fa9b30d4b4486437e`. Capability reaches `L5 local_real_execution_validated` / `internal` only through `PROM-T0028-002`; shared verified TLS/HA/replication, backup/recovery, durable authority, production data, Qdrant, cross-store recovery, claim release, and promotion remain blocked. `PROM-T0029`, `PROM-T0033`, `PROM-T0037`, and `PROM-T0041` are now independently available. |
| PROM-T0025 | Add production metadata database adapter profile | codex | completed | production-promotion | core PostgreSQL metadata profile/migration contracts plus ops-owned authorized adapter | yes; one isolated loopback PostgreSQL 18.4 container/schema lifecycle under v3 authorization; v1/v2 failed harness runs preserved; no shared production data, object/vector store, queue consumer, runner, science, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE, COMPUTE_RUN_REGISTRY, authorization/execution records | Completed in `INIT-0312` with `TEST-0713`. Core exposes `chem_compute_core.metadata_store_profile.v1` credential-free PostgreSQL URI/schema/SecretRef/TLS/timeout/P4 contracts and migration/receipt evidence; ops uses official `psycopg 3.3.4` for authorization-before-secret/connection refusal, identifier-safe schema SQL, parameterized values, atomic migration/write/rollback, exact replay, and same-version drift rejection. V1 stopped before database testing on the PostgreSQL 18 data-root change; v2 stopped on an over-strict Docker tmpfs inspect assumption. Fresh v3 used a pure checker shared by six offline fixtures and execution, stable preflight sha256 `b31e35197432295349f26bc4842ad22cd8fdaffa59a90ffa17e0148239ac8b2f`, integration `1 passed`, empty post-rollback migration history, no records table, `7,927,487` bytes, zero credential occurrences, zero container/port/volume residue, and final audit sha256 `7696311493bbab8d0edb4ea5e06fe6fb698071549e789901c527c452e1d79c4a`. Capability remains `L5 local_real_execution_validated` / `candidate`; shared verify-full TLS/HA, pooling, backup/restore, monitoring, durable authority, production data, object/vector storage, cross-store recovery, claim release, and promotion remain blocked. `PROM-T0026` is separately available. |
| PROM-T0024 | Promote runner transport readiness | codex | completed | production-promotion | bounded internal maturity decision for the shared profile-bound SSH/Slurm runner transport | no; registry-only capability promotion after `PROM-T0023`; no product code/field change, SSH, scheduler action, remote mutation, scientific input/result, claim release, or production promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0311` with `TEST-0712` and promotion record `PROM-T0024-001`. Evidence from exact transport binding (`PROM-T0021`), coherent lifecycle/failure refs (`PROM-T0022`), and authorized current-source jobs `41482`/`41483` (`PROM-T0023`) supports `promoted_internal`/`internal` use only for ticket-backed submit, poll, logs, checksum collection, and owned cancellation through the exact registered shared profile. `IF-0002` and `IF-0118` become internal; engine packages remain forbidden from direct SSH, Slurm, or subprocess bypass. Every downstream real call still needs a fresh authorization and evidence record. Persistent cross-process state/receipt authority, restart/manual takeover, input/artifact byte staging/transfer/storage, recovery dispatch, credential lifecycle, multi-cluster/sustained operation, engine science, artifact/claim release, and production use remain blocked. Rollback removes `PROM-T0024-001`, restores candidate status and `GAP-008`, blocks new downstream dependencies, and preserves all real-run evidence. `PROM-P006` and bounded `GAP-008` close; `PROM-T0025` is available under a separate database-write gate. |
| PROM-T0023 | Run authorized idle-node runner lifecycle smoke | codex | completed | production-promotion | current-source product `SshSlurmRunner` through profile-bound OpenSSH/Slurm on authorized idle resources | yes; authorization `auth.prom-t0023-runner-lifecycle-20260717-v1`; idle `cn8`; completion job `41482`; owned-cancellation job `41483`; bounded namespace, logs, six remote hashes, accounting, 19 product receipts, and execution evidence; no installed Chem MCP, scientific engine/result, remote deletion, other-user action, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, COMPUTE_RUN_REGISTRY, authorization YAML/execution JSONL, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0310` with `TEST-0711`. A byte-stable two-pass preflight bound commit `8b6d953`, current-source `yzw-cluster.slurm`, exact authorization/profile/path/resources, and two admitted payloads before first SSH. Job `41482` completed in two seconds with `ExitCode=0:0`; job `41483` emitted its startup log and was cancelled only through the shared product port, with `sacct` reporting `CANCELLED by 1000` after three seconds. Both used one node, one CPU, 64M, no GPU on `cn8`; marker/stdout/stderr hashes, 19 authorization receipts, 23 JSONL events, local logs/accounting, and manifest sha256 `48214347b99364b0b651a48789766efd8a5c0b1f9945645d7cf9e0ca6b7ec4dc` independently audit cleanly. Capability status advances to `authorized_real_validated` at L6 but remains `candidate`; one cluster/account, process-local runner state/receipt journal, no durable external authority, no input transfer/staging, no recovery dispatch, no engine science, and no promotion remain. `PROM-T0024` is available under its separate capability-promotion gate. |
| PROM-T0022 | Add runner transport integration tests | codex | completed | production-promotion | shared RunnerPort lifecycle integration evidence over the profile-bound ops SSH/Slurm adapter | no side effect; local simulated scheduler responses only; no SSH connection, scheduler command, remote read/write, installed Chem MCP use, durable store write, real compute, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0309` with `TEST-0710`. One simulated lifecycle exact-binds run identity, five action-scoped authorization receipts, normalized submit/running/collected/cancel states, log cursor/content, checksum artifact refs, ordered P0 lifecycle events, and a read-only fixture evidence lineage; typed submit/scheduler/collection/cancel failure classes and existing timeout paths are covered. No production source, public contract, SSH, scheduler, remote state, durable store, claim, science, or capability promotion changed. `PROM-T0023` is available under its separate real-compute/remote-mutation gate. Readiness: `L2_capability_slice` with no independent hard gate. Dependency gate passes for `PROM-T0021` profile-bound transport, core runner result contracts, ticket/authorization receipts, lifecycle event contracts, artifact receipts, and evidence-package refs; it fails for real transport, durable external authority, operational rollback, or dependable-upstream promotion. Closure before: lifecycle unit tests assert scheduler normalization and authorization refs, but no one integration scenario proves the submit/status/log/collect/cancel sequence retains a coherent run identity and citeable receipt/event/artifact/evidence chain across success, timeout, and failure paths. Expected after: current contracts and adapter-owned records provide one deterministic local integration package with exact refs and fail-closed mismatch tests; no new execution framework or remote call. Mock debt remains simulated scheduler output, process-local records, no remote byte transfer, no idle-node evidence, and no promotion. Mainline eligible because it shortens the path from the profile-bound adapter to auditable lifecycle evidence required by `PROM-T0023`. Allowed mode: `implementation_allowed`. Validation: focused RED/GREEN integration selector, related runner/contracts tests, then required core+ops selector and touched Ruff/Mypy/compile/structured/text/repository checks. Stop on public-contract expansion not already designed, SSH/network or scheduler action, credential access, persistent write, dependency adoption, capability promotion, or scientific claim. |
| PROM-T0021 | Bind SshSlurmRunner transport to authorized profile | codex | completed | production-promotion | core RunnerPort to ops-owned profile-bound OpenSSH/Slurm transport plus current-source MCP profile projection | no side effect in this standalone authorization/security task; no SSH connection, scheduler command, remote read/write, real compute, installed Chem MCP use, dependency adoption, engine bypass, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0308` with `TEST-0709`; frozen profile-bound OpenSSH transport, fail-closed binding/path/command checks, current-source MCP projection, refreshed bypass audits, and warning-free safe tar extraction are implemented locally. No SSH, scheduler command, remote mutation, real compute, installed Chem MCP use, claim release, or capability promotion occurred. `PROM-T0022` completed local integration evidence in `INIT-0309`; `PROM-T0023` is available for the separately authorized real run, and `PROM-T0024` retains the promotion gate. Readiness: standalone `L2_capability_slice` under the authorization/security hard gate; `PROM-T0022` is split because integration evidence is a separate queue item, while `PROM-T0023` is a real-compute/remote-mutation gate and `PROM-T0024` is capability promotion. Dependency gate passes for candidate implementation use of the shared `RunnerPort`, completed `SshSlurmRunner` skeleton, ticket-backed authorization/refusal receipts, bounded persistence/replay evidence from `PROM-T0008`/`PROM-T0012`, and current-source MCP job `41293`; it fails for dependable authorization authority, real runner evidence, or promotion. Closure before: runner lifecycle is tested only through an unbound recording executor while MCP invokes OpenSSH separately. Expected after: one frozen deployment transport profile binds runner profile, SSH target, remote root, real executable, command allowlist, timeout, and source ref; the concrete executor uses argument-list local subprocess plus POSIX-quoted remote commands, and current-source MCP exposes the same profile without becoming product authority. Mock debt after `PROM-T0022` remains no real network call, T0023 authorized idle-node lifecycle, durable receipt authority, manual takeover, and rollback/recovery. Mainline eligible because it replaces the injected-only transport edge and blocks profile/target/path/command substitution. Allowed mode: `implementation_allowed`; target is local contract/integration validation at candidate scope only. Validation: focused RED/GREEN transport/profile and source-MCP profile selectors, then required core+ops packages, touched Ruff/Mypy/compile, current-source fixture/structured/text/repository checks. Stop on any SSH/network call, scheduler mutation, secret/credential read or logging, path outside the configured remote root, installed Chem MCP use, direct engine SSH/SLURM path, new dependency, capability promotion, or scientific claim. |
| PROM-T0020 | Gate final domain input approval on structure evidence | codex | completed | production-promotion | shared core final-input approval contract consumed by VASP, Gaussian, MD, and ML input boundaries | no side effect; standalone public-contract gate only; no structure conversion/materialization, renderer call, scientific choice/default, runner dispatch, authorization issuance, real compute, remote mutation, persistent write, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0307` with `TEST-0708`. `chem_compute_core.final_input_approval.v1` binds one engine candidate ref/content SHA-256 to candidate-owned canonical/coordinate/method refs, typed conversion/topology/unit/reference/calibration/decision refs, reconstructed method-engine/digest evidence, and all four passing shared structure gates. It reconstructs copied/nested-mutated requests and decisions, hashes MD system+protocol, retains the ML frozen dataset snapshot, and emits deterministic approval IDs while every side-effect/science/promotion flag remains false. Same-ID structure/method/dataset mutation and cross-engine method-profile relabeling fail. VASP/Gaussian preflights require the complete decision instead of a naked ref. Capability remains `fixture_validated` / `candidate` at L2; later materialized file-byte equality, materialization, execution authorization, scientific success, claim release, dependable-upstream use, and promotion remain gated. `PROM-P005` and bounded `GAP-007` close; `PROM-T0021` is next under its separate authorization/security gate. |
| PROM-T0019 | Build calibrated reference-state package examples | codex | completed | production-promotion | evidence-bound reference-state, condition, unit, method-profile, source/gate hash, and release-ceiling examples | v1 authorized remote staging stopped before scheduler submission; v2 job `41471` is preserved as preliminary evidence after timeline/self-hash audit; final v3 job `41472` used current repository source, `cn3`, 48 cores, 1GB, and an explicit 10-minute ceiling, then collected/parsed/qualified artifacts. No final-input approval, accepted scientific claim, claim release, publication readiness, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE, COMPUTE_RUN_REGISTRY, authorization/execution records, COMPONENT_REGISTRY, INTERFACE_REGISTRY | Completed in `INIT-0306` with `TEST-0707`. The positive package binds job `41472`, explicit `298.15 K` / `1 atm` / ideal-gas-vacuum conditions, HF/STO-3G Opt/Freq method profile, unit/source/gate hashes, zero imaginary frequencies, and a thermal Gibbs projection to `engineering_validation` only. Prior job `41300` remains a fail-closed negative fixture with no invented temperature, pressure, standard state, or solvent. `ClaimReleasePolicy` now enforces its existing policy-specific level ceilings so record metadata cannot bypass them. Full core passed `530`; `PROM-T0020` is available under a separate public-contract hard gate. |
| PROM-T0018 | Implement topology, units, and method-profile validation gates | codex | completed | production-promotion | core-owned structure/topology/unit/reference-state/method-profile validation | local contract and optional dependency behavior only; no automatic scientific choice, provider call, structure materialization, store write, runner dispatch, real compute, remote mutation, final-input approval, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0305` with `TEST-0706`. `chem_compute_core.structure_scientific_validation.v1` adds four stable `GateResult` paths that reconstruct copied inputs; reject topology/ref/atom/bond/review inconsistencies; require explicit units and Pint-verified source-bound conversions; require reference source/value/unit/conditions/summary/policy/exact method-profile binding; reject implicit settings and same-version profile content drift; and emit canonical method-profile SHA-256 evidence. `capability.structure.scientific_validation_gates` is only `fixture_validated` / `candidate` at `L2 contract_validated`. No topology or scientific setting was inferred, no reference state was calibrated, and no final input or capability was approved. `PROM-T0019` is available under its separate scientific-default gate. |
| PROM-T0017 | Select structure conversion and topology implementation path | codex | completed | production-promotion | core-owned structure conversion/topology dependency and adapter selection | local B-drive dependency installation and disposable object tests only; no Chem MCP, persistent structure mutation, scientific default, final-input approval, store write, runner dispatch, real compute, remote mutation, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0304` with `TEST-0705`. The lazy `chem-compute-core[structure]` extra locks pymatgen `2026.5.4` for periodic materials, RDKit `2026.3.4` for molecular topology, ASE `3.29.0` for non-authoritative atomistic I/O interoperability, and Pint `0.25.3` for explicit units; all are aligned in `B:\Chem_Compute\.venv-main`. Future adapters must keep third-party objects internal and emit only Chem Compute canonical objects, conversion/unit/topology receipts, review packets, and gate refs. Open Babel was rejected for GPL-2.0-only licensing; MDAnalysis/MDTraj remain deferred to the MD owner. No scientific semantics or structure capability was promoted. `PROM-T0018` is available under its separate scientific-default hard gate. |
| PROM-T0016 | Promote research-decision mainline readiness | codex | completed | production-promotion | capability-promotion review for the evidence-bound research-decision-to-TaskGraph compiler and admission path | no real side effect; registry-only capability-promotion gate; no provider call, store write, final input, runner dispatch, real compute, remote mutation, claim release, or scientific result promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0303` with promotion record `PROM-T0016-001` and validation record `TEST-0704`. The deterministic `chem_compute_campaign.research_decision_task_graph.v1` compiler and source-backed TaskCenter/VASP admission behavior move from `integration_validated` / `candidate` to `promoted_internal` / `internal` for downstream no-side-effect implementation, integration, and preflight use. This promotion does not include `capability.research.input_provenance_chain`, `capability.research.method_modeling_parameter_decisions`, live/durable source or policy authority, persistent TaskGraph/TaskCenter services, final-input approval, authorization, runner dispatch, real scientific validation, accepted claims, claim release, or production readiness. `GAP-005` and `PROM-P004` are closed at this bounded contract scope; `PROM-T0017` is available under a separate dependency-adoption hard gate. |
| PROM-T0015 | Compile evidence-bound ResearchDecisionPackage into executable TaskGraph | codex | completed | production-promotion | evidence-bound research-decision compiler; campaign-owned public DAG contract and TaskGraph provenance/recovery admission | no real side effect; standalone public-contract gate only; no durable-store write, final-input compilation, runner dispatch, remote mutation, claim release, dependable-upstream use, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0302` at `L4 integration_validated` / `candidate`; `PROM-T0016` remains a separate capability-promotion gate. `chem_compute_campaign.research_decision_task_graph.v1` now requires a freshly revalidated evidence-bound package and matching CampaignSpec, emits deterministic typed nodes/edges with complete decision/evidence/recovery/provenance refs plus role/readiness/invalidation semantics, records source-package and graph SHA-256 digests, and keeps only the engine plan executable. TaskCenter and VASP-preview admission reject handwritten requests, generic `WorkflowGraph` downgrade, copied/tampered content, package/graph mismatch, non-engine executable nodes, CampaignSpec-divergent payloads, and post-construction copied-request substitution at the execution entry point. `TEST-0703` records the contract RED, focused/intermediate GREEN, complete-suite fixture repair, copied-request boundary checks, final campaign `127 passed`, final ops `193 passed`, targeted static checks, and repository validation. Reuse stayed within current Chem Compute contracts, Python SHA-256/JSON, and installed Pydantic; workflow frameworks remained references only and no dependency or compatibility layer was added. Mock debt remains local fixture refs, no live/durable source or policy authority, no persisted TaskGraph/TaskCenter service, no final domain input, no authorized scientific execution, no claim release, and no dependable-upstream or production promotion. `PROM-T0016` is available to record the explicit promotion decision or blockers. |
| PROM-T0014 | Require MethodDecision, ModelingDecision, and ParameterDecisionSet | codex | completed | production-promotion | explicit scientific method, modeling, and parameter decisions; campaign decision selection and TaskGraph decision-ref admission | no real side effect; scientific-default and method-profile contract gate only; no live source resolution, final-input compilation, TaskGraph mainline expansion, runner dispatch, remote mutation, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Readiness: standalone `L2_capability_slice` under the scientific-default hard gate; `PROM-T0015` is a separate public-contract gate and `PROM-T0016` is a capability-promotion gate. Required sources are `GAP-005`, `docs/04_PACKAGE_BOUNDARIES.md`, `docs/07_WORKFLOW_DAG_CONTRACT.md`, `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`, `docs/12_VALIDATION_AND_GATE_CONTRACT.md`, `docs/23_OPEN_SOURCE_REUSE_POLICY.md`, the three research-decision design-tree anchors and acceptance matrix, campaign package rules, and the relevant capability rows. Dependency gate passes for candidate use of `PROM-T0013` provenance-bound question/context/candidate/scoring records and `capability.research.workflow_score_matrix`; it fails for live/durable source authority, policy-backed approvals, final-input authority, executable mainline, real compute, claim release, or promotion. Closure before = `select_method_and_parameters` silently chooses the first method candidate, hard-codes parameter values, and fabricates rule/default source records. Closure after = callers must supply revalidated, versioned, selected-route-consistent `MethodDecisionModel`, `ModelingDecisionModel`, and `ParameterDecisionSetModel`; missing parameter authority and unresolved modeling choices remain explicit blockers, and existing engine-plan nodes must cite their decision refs. Mock debt remains local fixture decisions and unresolved live policy/source/approval authority, so the promotion ceiling is `L4 integration_validated` / `candidate`. Mainline eligible because the task removes a fixed-template scientific shortcut. Allowed action mode: `implementation_allowed`. Verification: focused RED/GREEN plus `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests -q`, touched Ruff/mypy/compile checks, repository contracts, and document checks. Completed in `INIT-0301`; `TEST-0702` records RED/GREEN, required campaign `111 passed`, adjacent TaskCenter `8 passed`, and closeout checks; `PROM-T0015` is available under its separate public-contract gate; stop on any automatic scientific selection, hidden default/source synthesis, external side effect, final-input approval, execution approval, claim release, or capability promotion. |
| PROM-T0013 | Bind research-question intake to source and evidence refs | codex | completed | production-promotion | research-question intake, context package, candidate workflow provenance, scoring admission, campaign + knowledge | no real side effect; public research-decision contract change only; no source-provider call, durable write, scientific-default change, TaskGraph compilation, runner dispatch, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0300` at `L4 integration_validated` / `candidate`. The versioned `chem_compute_campaign.research_input_provenance.v1` contract requires source/operator/intake-method/evidence refs at question intake, admits context sources only from the research question or `SourceQualityGate`, retains and extends refs in context, exact-binds them to every candidate, reconstructs copied models and checks the full chain before scoring, emits evidence-only score citations, and preserves rejected-route rationale/review reasons. `TEST-0701` records expected RED `20 failed, 19 passed`, version-record RED, unverified-source review RED, focused GREEN `40 passed`, adjacent cross-package `20 passed`, required campaign+knowledge `120 passed`, and closeout static/repository checks. Live/durable source or evidence authority, scientific method/model/parameter decisions, executable TaskGraph readiness, real compute, claim release, dependable-upstream status, and production promotion remain blocked. `PROM-T0014` completed in `INIT-0301`; `PROM-T0015` is available under its separate public-contract hard gate. |
| PROM-T0012 | Gate queue consumers with authorization and idempotency | codex | completed | production-promotion | ops-owned NATS JetStream durable pull consumer, authorization, external effect receipts, ACK/redelivery, shutdown, rollback, promotion review | authorized bounded loopback-only NATS consumer creation, message fetch/ACK/NAK, restart, ACL probes, and deletion of only the exact adapter-created consumer under immutable v1-v3 evidence roots; no remote/shared broker, scientific compute, runner dispatch, authoritative state write, claim release, or automatic recovery | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, COMPUTE_RUN_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0299` at `L5 local_real_execution_validated` / `candidate`; dependable-upstream promotion was reviewed and denied. Ops now exposes exact-bound durable pull consumer profiles, authorization refusal before connect, create-or-verify drift rejection, injected external effect handlers and receipt stores, receipt readback before ACK, replay deduplication, NAK retention, bounded shutdown, and authorization-gated rollback only for consumers created by the current adapter. `TEST-0700` records the `11` consumer tests, all `188` ops tests, and final v3 source-backed NATS acceptance: two messages/receipts, one NAK/redelivery, two restart deduplications with zero repeated handler effects, four denied ACL probes, two exact rollbacks, zero residual consumers/password occurrences, stopped PIDs `7572`/`37936`, and released ports. v1 records the corrected event-idempotency refusal and v2 records a pre-broker helper-generation failure; neither is acceptance evidence. Production durable idempotency storage, authoritative-state reconciliation, shared TLS/HA, and actual recovery dispatch remain explicit promotion blockers. `PROM-T0013` completed in `INIT-0300`; `PROM-T0014` is now available under its separate scientific-default hard gate. |
| PROM-T0011 | Connect retry, cancellation, and recovery reconstruction | codex | completed | production-promotion | durable recovery state, repair branch verification, campaign re-entry, core + ops + campaign | no new real side effect; prior durable replay evidence plus pure/fake-JetStream reconstruction only; no consumer, acknowledgement, runner dispatch, remote mutation, authoritative state write, automatic recovery, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0298`. `chem_compute_core.durable_recovery_reconstruction.v1` binds replay/event and policy-request hashes, typed failures, versioned retry policies, retry limits, one distinct authorization ref per retry, repair admission/patch/rollback/reproduce/focused/contract/restore/reentry evidence, and completion evidence. Ops places read-only recovery facts on durable replay receipts; campaign and the lower repair planner require the same branch, revalidate copied models, allow resume only, and never replace prior failure/cancel history. `TEST-0699` records focused `27 passed`, required ops+campaign `267 passed`, core `508 passed, 1 warning`, and the adjacent ticket-fixture repair. Maturity is `L4 integration_validated` / `candidate`; `PROM-T0012` owns consumers, recovery actuation, state reconciliation, shared deployment, and promotion. |
| PROM-T0010 | Replay lifecycle state from durable events | codex | completed | production-promotion | durable lifecycle event reads, projection rebuild, divergence detection, core + ops | authorized bounded local-only JetStream registration/publication/restart/direct-read validation in immutable v1-v6 namespaces; final v6 uses persisted content-bound authorization receipts, an independent replay-reader role, exact Stream and event validation, six ACL refusals, and explicitly non-authoritative caller-state comparison; no consumer, acknowledgement, queue worker, authoritative state write, remote/shared broker, scientific compute, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, COMPUTE_RUN_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0297` as standalone `L3_real_compute_or_infra` / `L5 local_real_execution_validated` candidate work under the database/broker-write gate. The security closeout added a third credential role, shared envelope semantic validation, full Stream drift checks, pre-read byte admission, durable authorization-receipt injection after restart, and non-authoritative divergence fields. Final v6 restored 14 receipts and 14 events, read 9,306 payload bytes, denied all six reader writes, found zero invalid messages/consumers/password leakage, stopped PIDs `7932` and `21256`, and released both ports. v1-v5 remain preserved failed/superseded evidence; `PROM-T0011` is released under its separate public-contract gate. |
| PROM-T0009 | Register durable lifecycle topics and broker profile | codex | completed | production-promotion | lifecycle event bus, durable topics, broker profiles, core + ops | authorized official NATS server/client plus bounded local-only JetStream registration, publish/readback, restart, retention, ACL, acknowledgement-loss, and sequence-anchor validation under fresh B-drive namespaces; no shared broker, remote action, scientific compute, state-authority write, claim release, or capability promotion | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, EXTERNAL_DEPENDENCY_REGISTRY, COMPUTE_RUN_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Readiness: standalone `L3_real_compute_or_infra` task under the queue-consumer hard gate; it is not batched with `PROM-T0010` because durable replay has a separate broker-write gate, `PROM-T0011` changes recovery contracts, and `PROM-T0012` is the capability-promotion gate. Required sources are `GAP-004`, `docs/09_DATA_PLATFORM_CONTRACT.md`, `docs/14_REAL_COMPUTE_AUTHORIZATION.md`, `docs/16_OBSERVABILITY_AND_OPERATIONS.md`, `docs/23_OPEN_SOURCE_REUSE_POLICY.md`, ADR-0004, ADR-0007, the design-tree event-bus topic/replay specification, and core/ops package rules. Dependency gate passes for candidate use of the typed lifecycle envelope/topic policy, authorization tickets/receipts, `SecretRef`, authoritative-state sequence anchors, local reducer, and completed persistence evidence; it fails for authoritative JetStream state, consumers, replayed side effects, durable reconstruction, recovery reentry, shared production broker readiness, claim release, or dependable-upstream promotion. Official NATS JetStream and `nats-py` were selected over a hand-written broker; third-party objects remain inside ops. Completed in `INIT-0296`: core owns the v1 topic/retention/profile/register/publish/anchor contract with four-reference separation, exact profile binding, P3 minimum, content-bound authorization, semantic ordering, contiguous admission, and bounded capacity. Ops deep-snapshots inputs, requires four pairwise-distinct runtime credential values, creates or verifies immutable Streams including `template_owner`, validates duplicate receipts through the process journal, protects authorization/anchor/concurrency headers, distinguishes official wrong-last errors, reconciles provable lost acknowledgements, returns `OUTCOME_UNKNOWN` for unresolved writes, and performs exact readback. Final run `run.prom-t0009.local-jetstream-20260716-v9` under `auth.prom-t0009-local-jetstream-v9-20260716` registered nine bounded Streams, denied all unauthenticated/out-of-role probes, enforced duplicate/content/order/ticket/profile rules, stored one concurrent sequence-3 contender, restored three messages, reconciled sequence-4 ACK loss, expired four messages, and stored anchored sequence 5; final state was one message, zero consumers, released ports, zero credential occurrences, and `failure_count=0`. v1-v8 remain preserved historical evidence, including the v8 wrong-last misclassification failure. `TEST-0697` records RED `3 failed`, GREEN `3 passed`, focused `35 passed`, and required core+ops `660 passed, 1 warning`. `PROM-T0010` is released under its separate broker-write gate; consumers, replay/state reconstruction, recovery reentry, shared broker, claim release, and promotion remain blocked. |
| PROM-T0008 | Backfill prior real-smoke artifacts into durable evidence packages | codex | completed | production-promotion | recorded smoke ingestion, artifact/provenance/evidence storage, ops | authorized reads of the four existing SYS-P019 local artifact roots plus writes only to a new B-drive local immutable object-store root; no remote action or new scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, COMPUTE_RUN_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Readiness: standalone `L3_real_compute_or_infra` task under the database/object-store-write hard gate using `GAP-003`, `GAP-018`, `COMPUTE_RUN_REGISTRY`, the four `SYS-T0079` to `SYS-T0082` authorization/execution records and manifests, `docs/14_REAL_COMPUTE_AUTHORIZATION.md`, `docs/23_OPEN_SOURCE_REUSE_POLICY.md`, `ADR-0007`, `ADR-0012`, and core/ops package rules. Dependency gate passes for candidate use of `PROM-T0005` ArtifactStore, `PROM-T0006` ProvenanceStore, and `PROM-T0007` EvidenceStore only. Preflight independently verified all 61 recorded files across VASP/Gaussian/MD/ML: every path exists and every size/SHA-256 matches its manifest. Closure requires one ops-owned normalized local ingestion flow that rejects authorization, source-root escape, manifest/run/task mismatch, missing/zero/tampered source handling ambiguity, evidence-ceiling escalation, partial qualification promotion, and storage failure; persists verified non-empty unique artifacts plus source manifests, provenance graphs, and evidence packages; preserves original authorization/run/task citations and an explicit blocked production-qualification gate; performs one authorized current-source four-engine backfill/readback under a new B-drive root; and records durable refs without changing the original scientific claims. Allowed mode: `integration_allowed`; target is `L5 local_real_execution_validated` / `candidate`, not production promotion. Stop on any source hash/size/path mismatch, authorization refusal, unbounded root, object budget breach, overwrite/delete, shared infrastructure, remote access, evidence level/ceiling escalation, claim release, scientific acceptance, or capability promotion. Completed in `INIT-0295`: `TEST-0696` records trusted source-registry and authorization-file ID binding, four-engine failure refusal, cumulative bounded source-read plus object/storage admission, post-admission growth refusal, invalid-budget authorization denial, nested write-receipt and immediate graph/package readback integrity, focused `37 passed`, required ops `130 passed`, repository-contract validation, and current-source run `run.prom-t0008.recorded-smoke-backfill-20260715-v5`. The final run admitted and consumed exactly 2,646,595 source-read bytes, persisted 60 source objects plus four provenance/evidence pairs, independently verified 68 content/metadata pairs, and retained VASP/Gaussian/MD as authorized-real-compute evidence and ML as model prediction at an engineering-only ceiling with production qualification blocked. Maturity remains `L5 local_real_execution_validated` / `candidate`; shared S3/MinIO, retention/recovery, claim release, science, and promotion remain blocked. `PROM-T0009` is released under its separate queue-consumer gate. |
| PROM-T0007 | Persist evidence packages with tamper checks | codex | completed | production-promotion | evidence packages, artifact/provenance storage, core, ops | authorized local artifact-store writes only; no shared S3/MinIO, database, queue, remote action, claim release, or scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, COMPONENT_REGISTRY, COMPUTE_RUN_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Readiness: standalone public-contract hard gate using `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`, `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`, `docs/02_ARCHITECTURE_INVARIANTS.md`, `docs/14_REAL_COMPUTE_AUTHORIZATION.md`, `docs/23_OPEN_SOURCE_REUSE_POLICY.md`, `ADR-0007`, `ADR-0012`, the external EvidencePackage field spec/example, and core/ops package rules. Dependency gate passes for candidate use of `PROM-T0005`'s `ArtifactStore`, `PROM-T0006`'s `ProvenanceStore`, and existing `EvidencePackage`, assembly, lineage-query, evidence-level, and claim-eligibility ceiling contracts; no shared production store, signed authorization authority, claim release, or scientific acceptance is inferred. Closure requires one versioned evidence-store document/port, stable canonical serialization and schema, bindings for artifacts, logs, validation refs/statuses, source citations, authorization receipts, provenance storage ref, evidence level and claim ceiling, an ArtifactStore-only ops adapter that verifies the provenance graph cites the package, tamper/noncanonical/storage-identity refusal, read-only projection, and an authorized current-source local write/secure-retry/read smoke. Mainline eligible because it persists the existing evidence package boundary without adding a second artifact/provenance store or third-party authoritative model. Allowed mode: `integration_allowed`; target is `L5 local_real_execution_validated` / `candidate`, not production promotion. Stop on authorization failure, direct I/O outside `ArtifactStore`, provenance/package mismatch, evidence ceiling escalation, hash/manifest/identity failure, shared infrastructure access, overwrite/delete, claim release, scientific inference, or capability promotion. Completed in `INIT-0294`: `TEST-0695` records canonical/schema/ceiling/receipt/provenance-role/tamper tests, authorized local graph/package write-secure-retry-read evidence, and required `588 passed, 1 warning`; maturity remains `L5 local_real_execution_validated` / `candidate`. `PROM-T0008` is released under its separate database/object-store-write gate; prior-smoke backfill, shared storage, claim release, science, and promotion remain blocked. |
| PROM-T0006 | Persist provenance graph and lineage round trips | codex | completed | production-promotion | provenance, lineage, artifact storage, core, ops | authorized local artifact-store writes only; no shared S3/MinIO, database, queue, remote action, or scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, COMPONENT_REGISTRY, COMPUTE_RUN_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0293` under the standalone public-contract gate and the recorded reading pack. Added `chem_compute_core.provenance_store.v1`, `ResultPackage`, canonical graph/schema/hash/object-key contracts, and the ops `ArtifactStore`-backed adapter with no direct I/O or legacy compatibility. Required lineage, round-trip reconstruction, duplicate/orphan/cycle/role validation, tamper/noncanonical/storage-identity refusal, secure retry, and current-source authorized local persistence are recorded in `TEST-0694` and `run.prom-t0006.local-provenance-store-20260715-v1`. Maturity is `L5 local_real_execution_validated` / `candidate`; evidence-package persistence, shared storage, retention/recovery, claim release, scientific acceptance, and production promotion remain gated. `PROM-T0007` is released under its separate public-contract gate. |
| PROM-T0005 | Implement durable artifact-store adapter contract | codex | completed | production-promotion | artifact storage, authorization, core, ops | authorized local filesystem object-store writes only; no shared S3/MinIO or database write | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, COMPONENT_REGISTRY, COMPUTE_RUN_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0292` as a standalone `L3_real_compute_or_infra` task under the database/object-store write gate. The greenfield `chem_compute_core.artifact_store.v1` port now has typed write/read receipts and errors; `chem_compute_ops.LocalArtifactStoreAdapter` binds the exact configured profile and ticket before writes, installs immutable content-addressed object/canonical-manifest pairs, preserves media type, role, producer/run and authorization refs, verifies content/manifest hashes, requires the prior manifest hash for existing-pair retries, and rejects missing, tampered, blind-retry, spoofed, unsafe, over-budget, unauthorized, or shared paths. Current-source run `run.prom-t0005.local-artifact-store-20260713-v3` proves a real B-drive write/secure-retry/read round trip with no shared infrastructure. Maturity is `L5 local_real_execution_validated` / `candidate`; shared S3/MinIO, durable provenance/evidence stores, signed authorization authority, retention/deletion/recovery, claim release, and production promotion remain debt. `PROM-T0006` is released under its separate public-contract hard gate. |
| PROM-T0004 | Promote authorization gate as dependable upstream | codex | completed | production-promotion | authorization, capability-promotion, core, ops, cli, mcp | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, COMPONENT_REGISTRY, PRODUCTION_GAP_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0291` as a standalone capability-promotion review. Dependency gate passed on `PROM-T0001` inventory, `PROM-T0002` ticket enforcement, and `PROM-T0003` stable decision receipts, but closure failed for dependable-upstream promotion because receipts are process-local, not signed or time-authoritative, real runner transport is not promoted, CLI pre-runner refusals and developer MCP file-ticket paths do not emit the shared receipt, and manual-takeover execution plus rollback/recovery integration remain missing. Capability status stays `integration_validated` / `candidate`; approved downstream use is limited to candidate local-runner/evidence-package refs and negative admission tests. `PROM-T0005` is released under the separate database/object-store write hard gate. |
| PROM-T0003 | Emit approval, refusal, and manual-takeover receipts | codex | completed | production-promotion | authorization, receipts, core, ops | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0290` under the standalone public-contract hard gate. Added deterministic content-addressed `chem_compute_core.authorization_receipt.v1` refs for approval, refusal, expiration, wrong scope, over-budget, and manual-takeover decisions; one-pass gate+receipt evaluation; projected approval/risk refs; no-op/local-fake/SSH-Slurm lifecycle result linkage and process-local lookup. `TEST-0691` records required `499 passed, 1 warning`. Durable/signed persistence, real transport, CLI pre-runner refusal convergence, developer MCP file-ticket convergence, manual-takeover execution, and capability promotion remain blocked for `PROM-T0004` review or later gated tasks. |
| PROM-T0002 | Enforce authorization tickets across mutable entry points | codex | completed | production-promotion | authorization, side-effect, core, ops, campaign, cli, mcp | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0289`. Readiness: `L2_capability_slice` under the standalone authorization/security hard gate; dependency gate passed on the existing ticket validator and `PROM-T0001` audit; closure gate requires CLI, campaign no-op admission, concrete runners, and canonical Gaussian remote submit to use ticket-backed authorization or reject before handle creation, transport calls, or remote preflight; mock debt remains for real transport and durable stores; allowed mode was `implementation_allowed`; promotion remains blocked until `PROM-T0003` receipts and `PROM-T0004` review. |
| PROM-T0001 | Inventory production side-effect entry points | codex | completed | production-promotion | authorization, side-effect-audit, core, ops, cli, mcp | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, AGENT_PRODUCTION_PROMOTION_QUEUE | Completed in `INIT-0288`; refreshed the structured side-effect entrypoint audit so every known CLI/API/runner/queue/storage/remote/MCP/developer-tool path records current gate strength, missing production blocker, next code files, next test files, and next `PROM-T####` boundary. Readiness: `implementation_allowed` for audit-only metadata; `PROM-T0002` remains the next available task and is split because it crosses the authorization/security hard gate. |
| TASK-0009 | Add execution routing and implementation task registry model | assistant | completed | P1 | repo-governance, execution-system | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, DECISION_LOG, RISK_REGISTER, ADR_INDEX | Established route-based execution model without adding business implementation. |
| TASK-0010 | Inventory old project provider/source configuration as redacted candidates | assistant | completed | P2 | source-governance, legacy-reuse, security | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, SOURCE_REGISTRY, LEGACY_REUSE_LEDGER, OSS_REUSE_LEDGER | Inventoried redacted legacy provider/source candidates and selected official/API or future narrow adapter paths; no secret values copied. |
| TASK-0011 | Implement first source provider dry-run adapter | assistant | completed | P2 | source-governance, lit, knowledge | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, SOURCE_REGISTRY, OSS_REUSE_LEDGER, INTERFACE_REGISTRY | Added Crossref dry-run adapter with official API behavior reference, provider metadata, and non-claim engineering evidence. |
| TASK-0012 | Add artifact and provenance dry-run vertical slice | assistant | completed | P3 | core-contracts, artifact-provenance | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER | Added dry-run evidence packet builder linking artifact receipts, provenance events, and engineering-only evidence without storage or event-system duplication. |
| TASK-0013 | Add first parser fixture replay contract | assistant | completed | P4 | engine-plugin, evidence-governance | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, LEGACY_REUSE_LEDGER, OSS_REUSE_LEDGER | Added VASP OSZICAR fixture replay contract with parser-replay evidence capped at engineering validation. |
| TASK-0014 | Add first engine plugin skeleton without real compute | assistant | completed | P5 | engine-plugin | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER | Added no-real-compute VASP plugin skeleton using core plugin, method profile, runner, bundle, and gate contracts. |
| TASK-0015 | Add authorized no-op runner and compute ledger flow | assistant | completed | P6 | real-compute, ops, runner | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPUTE_RUN_REGISTRY, RISK_REGISTER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER | Added local no-op runner flow with authorization and budget gates; no SSH, SLURM, VASP, Gaussian, MD, ML training, database, queue, or object-store writes. |
| TASK-0016 | Add campaign dry-run orchestration and draft claim evidence binding | assistant | completed | P7 | campaign, knowledge-flow, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added a campaign-owned dry-run orchestration receipt that uses core workflow, plugin, runner, evidence, and draft-claim contracts without real compute or knowledge-store writes. |
| TASK-0017 | Add knowledge dry-run claim evidence projection | assistant | completed | P7 | knowledge-flow, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added a knowledge-owned in-memory projection that binds a hypothesis, dry-run evidence, and draft claim using core contracts without creating a knowledge store or promoting scientific claims. |
| TASK-0018 | Add CLI campaign dry-run vertical slice | assistant | completed | P7 | CLI, campaign, knowledge-flow, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added user-runnable `chem-compute campaign dry-run` JSON output that delegates to campaign/knowledge/lit/core dry-run APIs without real compute or CLI-owned scientific logic. |
| TASK-0019 | Add CLI campaign plan JSON-spec dry-run | assistant | completed | P7 | CLI, campaign, workflow-planning, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added `chem-compute campaign plan --spec` and a campaign-owned JSON-spec planner that emits an inspectable dry-run plan without providers, plugin renderers, runners, storage, or claim release. |
| TASK-0020 | Add CLI campaign plan spec-file dry-run | assistant | completed | P7 | CLI, campaign, workflow-planning, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added `chem-compute campaign plan --spec-file` and a checked-in example spec so plan dry-runs are repeatable from files without providers, runners, storage, or real compute. |
| TASK-0021 | Add CLI campaign dry-run spec-file receipt | assistant | completed | P7 | CLI, campaign, knowledge-flow, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added `chem-compute campaign dry-run --spec-file` so a checked-in campaign spec can produce an end-to-end dry-run receipt without real compute, live providers, stores, queues, or claim release. |
| TASK-0022 | Add CLI campaign spec validation dry-run | assistant | completed | P7 | CLI, campaign, workflow-planning, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added `chem-compute validate campaign-spec --spec-file` so local campaign specs can be checked without provider calls, renderers, runners, stores, or claim release. |
| TASK-0023 | Add CLI campaign spec inline validation dry-run | assistant | completed | P7 | CLI, campaign, workflow-planning, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added `chem-compute validate campaign-spec --spec` so inline local campaign specs can be checked without provider calls, renderers, runners, stores, or claim release. |
| TASK-0024 | Add CLI campaign dry-run inline spec receipt | assistant | completed | P7 | CLI, campaign, knowledge-flow, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added `chem-compute campaign dry-run --spec` so inline local campaign specs can produce the existing end-to-end dry-run receipt without provider calls, real compute, stores, queues, or claim release. |
| TASK-0025 | Align campaign spec engine ID with VASP plugin registration | assistant | completed | P7 | campaign, CLI, engine-plugin, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Aligned campaign plan and validation specs with the canonical registered VASP dry-run plugin ID `vasp.default`, so plan, validate, and dry-run receipts use one engine ID contract without aliases, providers, runners, stores, or claim release. |
| TASK-0026 | Align campaign spec method profile with VASP dry-run profile | assistant | completed | P7 | campaign, CLI, engine-plugin, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Aligned campaign plan and validation specs with the canonical VASP dry-run method profile ID `vasp.dry_run.skeleton.v1`, so plan, validate, and dry-run receipts share one method-profile contract without schema engines, providers, runners, stores, or claim release. |
| TASK-0027 | Align campaign spec literature provider with Crossref dry-run provider | assistant | completed | P7 | campaign, CLI, literature, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Aligned campaign plan and validation specs with the current Crossref dry-run provider ID `provider.crossref`, so plan, validate, and dry-run receipts share one literature-provider contract without schema engines, live providers, stores, queues, or claim release. |
| TASK-0028 | Propagate campaign spec literature rows into dry-run receipt | assistant | completed | P7 | campaign, CLI, literature, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Aligned dry-run receipt `--spec` / `--spec-file` Crossref request previews with the validated `literature_query.rows` value without live provider calls, stores, queues, or claim release. |
| TASK-0029 | Require positive literature rows in campaign specs | assistant | completed | P7 | campaign, CLI, literature, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Tightened campaign-owned spec validation so `literature_query.rows` must be a positive integer before plan, validation, or dry-run receipt construction; no live provider calls, stores, queues, or claim release. |
| TASK-0030 | Propagate campaign spec requested properties into dry-run receipts | assistant | completed | P7 | campaign, CLI, workflow-planning, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Aligned dry-run receipt `--spec` / `--spec-file` task payloads with the validated `task.requested_properties` list while preserving argument-mode default `dry_run_input_wiring`; no real compute, stores, queues, or claim release. |
| TASK-0031 | Expose engine metadata in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, engine-plugin, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt engine metadata for the registered VASP dry-run plugin and method profile so plan, validate, and receipt outputs share inspectable engine identifiers; no real compute, stores, queues, or claim release. |
| TASK-0032 | Expose method profile in campaign dry-run task payloads | assistant | completed | P7 | campaign, CLI, engine-plugin, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt `task.method_profile_id` from the underlying `CalculationTask` so plan, validate, and receipt task payloads share the canonical VASP dry-run method profile; no real compute, stores, queues, or claim release. |
| TASK-0033 | Expose workflow node details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, workflow-planning, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt workflow node details from existing `WorkflowGraph` node references and dependencies while preserving `node_ids` and `edges`; no workflow engine, real compute, stores, queues, or claim release. |
| TASK-0034 | Expose evidence traceability refs in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, artifact-provenance, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt evidence traceability refs from the existing `EvidenceRecord`: artifact refs/roles, gate refs/statuses, and provenance event refs; no stores, workflow engines, real compute, queues, or claim release. |
| TASK-0035 | Expose input bundle preview in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, engine-plugin, artifact-provenance, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt input bundle preview details from the existing `MaterializedInputBundle`: task ID, workdir string, command preview, and artifact count; no file writes, real compute, stores, queues, or claim release. |
| TASK-0036 | Expose validation gate details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, engine-plugin, validation, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt validation gate details from the existing `GateResult`: gate ID, status, severity, message, evidence refs, blockers, and recommendations; no new validators, stores, real compute, queues, or claim release. |
| TASK-0037 | Expose runner gate details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, runner, validation, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt runner gate details from existing no-op runner authorization and resource-budget `GateResult` values; no new runners, validators, stores, real compute, queues, or claim release. |
| TASK-0038 | Expose run observation details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, runner, observability, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt submitted/completed run observation details from existing no-op runner `RunObservation` values; no new runners, observability backends, stores, real compute, queues, or claim release. |
| TASK-0039 | Expose run artifact receipt details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, runner, artifact-provenance, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Added dry-run receipt run artifact receipt details from existing no-op runner `ArtifactReceipt` values; no new artifact stores, provenance stores, runners, real compute, queues, or claim release. |
| TASK-0040 | Expose run provenance event details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, runner, artifact-provenance, observability, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing no-op runner `ProvenanceEvent` details in campaign dry-run JSON; no provenance store, event bus, real compute, queues, or claim release. |
| TASK-0041 | Expose compute run registry entry details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, runner, observability, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing no-op runner `ComputeRunRegistryEntry` details as structured `run.registry_entry` JSON while preserving `markdown_row`; no registry store, runner, real compute, queues, or claim release. |
| TASK-0042 | Expose claim release policy details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, evidence-governance, claim-release | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing dry-run `ClaimReleasePolicy` details as structured `claim.release_policy` JSON while preserving draft-only claim release; no policy engine, claim-review workflow, stores, real compute, queues, or external claim release. |
| TASK-0043 | Expose draft claim evidence binding details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, evidence-governance, claim-release | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing dry-run `Claim` version, evidence refs, release policy ref, and limitations in campaign dry-run JSON while preserving draft-only claim release; no claim store, review workflow, policy engine, real compute, queues, or external claim release. |
| TASK-0044 | Expose knowledge projection graph details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, knowledge-flow, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing in-memory knowledge projection node and edge details in campaign dry-run JSON while preserving counts, claim-support gate, dry-run evidence ceilings, and no persistent knowledge store. |
| TASK-0045 | Expose evidence descriptive metadata in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing dry-run `EvidenceRecord` summary, extraction method, confidence, and metadata in campaign dry-run JSON without new evidence stores, schema engines, real compute, or claim release. |
| TASK-0046 | Expose gate metric details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, validation, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing `GateResult.metrics` `Quantity` values in campaign dry-run validation and runner gate JSON without new validators, schema engines, stores, real compute, or claim release. |
| TASK-0047 | Expose knowledge claim-support gate details in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, knowledge-flow, validation, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing in-memory knowledge projection `claim_support_gate` as the full shared `GateResult` payload without new knowledge stores, validators, schema engines, real compute, or claim release. |
| TASK-0048 | Expose literature provider metadata in campaign dry-run receipts | assistant | completed | P7 | campaign, CLI, literature, source-governance, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, SOURCE_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, DUPLICATION_LEDGER, RISK_REGISTER | Exposed existing Crossref dry-run `SourceProvider` metadata under `literature.provider` without live provider calls, source stores, schema engines, secret values, real compute, or claim release. |
| TASK-0049 | Shift task selection to capability-slice workflow | assistant | completed | P1 | repo-governance, execution-system | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, DECISION_LOG, RISK_REGISTER | Updated existing execution rules to prioritize real capability slices over standalone receipt-field or ledger-only tasks; no new workflow document. |
| TASK-0050 | Extend VASP OSZICAR fixture replay with convergence summary | assistant | completed | P7 | vasp, parser, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed fixture ionic/electronic convergence summary in `INIT-0056`; registry status corrected so future rounds do not resume stale work. |
| TASK-0051 | Add VASP dry-run input renderer file manifest fixture | assistant | completed | P7 | vasp, renderer, artifact-provenance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in `INIT-0117`: VASP dry-run renderer bundles now expose a no-write `file_manifest` for `POSCAR`, `INCAR`, `KPOINTS`, and `POTCAR`, and campaign CLI dry-run payloads serialize it. No final input approval, runner dispatch, artifact-store write, evidence-ledger write, claim release, real compute, or capability promotion was added. |
| TASK-0052 | Add fixture-backed Crossref record normalization summary | assistant | completed | P7 | literature, provider, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, SOURCE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in `INIT-0058`; dry-run literature receipts now expose fixture-backed normalized Crossref records, record summaries, and quality notes without live provider calls. |
| TASK-0053 | Bind VASP parser replay evidence into campaign dry-run | assistant | completed | P7 | campaign, vasp, evidence-governance | no external compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in `INIT-0059`; campaign dry-run receipts now bind fixture-backed VASP parser replay metadata, gate refs/statuses, and provenance refs into dry-run evidence without live compute. |
| TASK-0054 | Add dependency- and closure-gated Codex task admission | assistant | completed | P1 | repo-governance, execution-system | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, DECISION_LOG, RISK_REGISTER, ADR_INDEX | Completed in `INIT-0060` and closed out in `INIT-0083`; capability-gated admission protocol, capability registry, readiness and promotion templates, verifier checks, and ledger rules are in place so completed tasks cannot masquerade as promoted upstream capability. |
| TASK-0055 | Audit current completed tasks for dependency, closure, and promotion readiness | assistant | completed | P1 | repo-governance, execution-system, capability-governance | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, RISK_REGISTER | Process-only audit completed in `INIT-0114`; current C2/core/ops/knowledge/lit mainline capabilities remain candidate, mostly unit/fixture-level upstreams, older dry-run integrations cannot bypass ResearchDecisionPackage gates, and no product code or capability promotion changed. |
| TASK-0056 | Re-sequence near-term queue by closed-loop distance reduction | assistant | completed | P1 | repo-governance, execution-system, capability-governance | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, RISK_REGISTER | Process-only resequencing completed in `INIT-0115`; it selected `TASK-0076` as the next mainline at that time and kept downstream `TASK-0051` candidate until the ResearchDecisionPackage-gated local execution-readiness package closed the immediate TaskGraph-to-TaskCenter gap. |
| TASK-0057 | Adopt production-first execution defaults | assistant | completed | P1 | repo-governance, execution-system | authorized real validation allowed when isolated and logged | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, DECISION_LOG, RISK_REGISTER | Process-only update: Codex must prefer production libraries, official tools/docs, web-researched scientific semantics, and authorized idle-resource validation over hand-written substitutes; no product code changed. |
| TASK-0058 | Author end-state Research OS design documentation tree from current repo, legacy systems, and OSS references | assistant | in_progress | P1 | repo-governance, system-design, legacy-reuse, oss-reuse | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, DECISION_LOG, RISK_REGISTER | Design-only task: synthesize current Chem Compute contracts, legacy execution lessons, and official OSS architecture references into a desktop-hosted Chinese design-document tree that acts as the future implementation mother set. |
| TASK-0059 | Add local design KB vector indexer and slice retrieval gate | assistant | completed | P1 | developer-tooling, knowledge-ops, execution-system | live embedding API call only; no scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, DECISION_LOG, RISK_REGISTER | Completed in `INIT-0062`; local SQLite/SiliconFlow design KB index and slice pre-development retrieval gate now return must-read originals, local tool audit hits, OSS/legacy context, and evidence-boundary reminders before implementation. |
| TASK-0060 | Add project-owned MCP servers for design KB, legacy reuse, and local runtime | assistant | completed | P1 | developer-tooling, mcp-integration, execution-system | local MCP stdio registration and local process smoke only; no scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, DECISION_LOG, RISK_REGISTER | Completed in `INIT-0063`; project-owned MCP server source, wrappers, installer, tests, install docs, installed local Codex runtime copy, and local Codex `config.toml` registrations now expose design KB, legacy reuse, and local runtime tools. |
| TASK-0061 | Add project-owned MCP servers for WSL runtime, remote cluster, remote transfer, and VASPKIT/VTST | assistant | completed | P1 | developer-tooling, mcp-integration, remote-ops, vasp-tooling | local MCP stdio registration and non-compute protocol/profile smoke only; installed tools can perform SSH/transfer/tool actions when explicitly called | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, DECISION_LOG, RISK_REGISTER | Completed in `INIT-0064`; second-wave project MCP servers now expose direct WSL command/Python/wrapper calls, SSH/module/scheduler/log calls, scp/sftp/rsync/rclone/checksum/pack transfer calls, and VASPKIT/VTST WSL/remote/local-wrapper calls, with installed local Codex registrations for all seven project MCP servers. |
| TASK-0062 | Add VASP MCP task-readiness audit checklist | assistant | completed | P1 | developer-tooling, mcp-integration, vasp-tooling | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in `INIT-0084`; `chem-vasp` now exposes a 26-section VASP rule catalog and task-readiness audit, wires audit blockers into family acceptance, emits structured PASS/WARN/REVIEW/BLOCK/FAIL/RUNNING/PENDING findings, and routes specialized follow-up checks to structure/defect/electronic/remote/VASPKIT MCP owners without adding new dependencies or claiming product-level VASP acceptance. |
| TASK-0063 | Add VASP MCP compute-task audit aggregator | assistant | completed | P1 | developer-tooling, mcp-integration, vasp-tooling | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in `INIT-0085`; `chem-vasp` now exposes compute-task audit aggregation, dependency DAG checking, cost/queue strategy estimation, and canonical directory duplicate detection as developer-tool JSON checks without adding dependencies or product runtime state. |
| TASK-0064 | Expand Gaussian/QC MCP expert tooling and workflow helpers | assistant | completed | P1 | developer-tooling, mcp-integration, gaussian, qc-workflow, structure, remote-ops | local parser/renderer/tool smoke; remote Gaussian commands require explicit tool calls and submit/cancel/cleanup require authorization tickets | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, DECISION_LOG, RISK_REGISTER | Completed in `INIT-0091`; `chem-gaussian` now exposes shared-engine Gaussian rendering, auditing, cclib-backed parsing, scientific gates, recovery, checkpoint/fchk/cube helpers, remote Gaussian utilities were added to remote/transfer MCPs, Gaussian structure helpers were added to `chem-structure`, four QC helper MCPs were registered, and the local Codex MCP installer now registers 28 servers while preserving product-boundary fields and authorization gates. |
| TASK-0065 | Reconcile VASP/remote shared MCP contracts for scheduler, restart, and diagnostics | assistant | completed | P1 | developer-tooling, mcp-integration, remote-ops, vasp-tooling, gaussian | local parser/fixture/tool smoke; remote submissions remain authorization-gated | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, COMPUTE_RUN_REGISTRY, RISK_REGISTER | Completed in `INIT-0098`; VASP/remote campaign classification, monitor summaries, restart planning, numeric anomaly diagnosis, parent/interface audit severity, node eligibility/filtering, Gaussian high-level manifest/authorization/workfile helpers, stability/checkpoint/ModRedundant parsing, router exposure, and Slurm pending `NumNodes=1-1` verification are covered by focused tests and installed cold-start smoke. |
| TASK-0066 | Repair MCP safe-submit, Gaussian resource rewrite, progress, and audit gaps | assistant | completed | P1 | developer-tooling, mcp-integration, remote-ops, gaussian, vasp-tooling | fixture/router smoke only; no real submit/cancel/remote write | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY | Completed in `INIT-0099`; VASP preflight now blocks same-workdir active jobs, numeric anomaly warnings use stable names, Gaussian canonical submit supports authorized pending queue with split Slurm/Gaussian CPU resources and recovery lineage, Link0 resources can be structurally rewritten, remote Gaussian progress is aggregated, remote shell side-effect audit escalates scheduler writes, and router/tool discovery smoke covers the exposed tools. |
| TASK-0067 | Repair residual Gaussian remote MCP regressions with real validation | assistant | completed | P1 | developer-tooling, mcp-integration, gaussian, remote-ops | authorized yzw-cluster Gaussian validation job and artifact collection only; no production artifact promotion or scientific acceptance | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, COMPUTE_RUN_REGISTRY | Completed in `INIT-0100`; Gaussian/remote MCP now expands default output globs, accepts `allowed_actions` authorization tickets, avoids Link9999 false errors on normal terminations, accepts `Guess=Read Geom=AllCheck`, normalizes equivalent memory aliases, suggests the site Gaussian module, returns compact submit payloads by default, and exposes node class/eligible partitions for resource policy. Real validation submitted job `40936`, collected `.log/.chk/.out/.err`, and parsed `normal_termination=true` without promoting scientific success. |
| TASK-0068 | Add research-backed VASP settings recommendation MCP | assistant | completed | P1 | developer-tooling, mcp-integration, vasp-tooling, method-advice | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY | Completed in `INIT-0106`; `chem-vasp` now exposes read-only `vasp_recommend_task_settings`, which combines POSCAR structure parsing, task family, system type, method-profile defaults, and official-documentation evidence refs into review-required Selective Dynamics, INCAR, and KPOINTS recommendations. It does not write input files, submit jobs, bypass C2 MethodDecision, certify scientific correctness, or promote final VASP inputs. |
| TASK-0069 | Add unified research-backed engine recommendation router | assistant | completed | P1 | developer-tooling, mcp-integration, method-advice, literature-source | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY | Completed in `INIT-0107`; `chem-compute` now exposes read-only `chem_compute_recommend_engine_settings`, which emits Codex/web/Firecrawl/scholarly-provider search plans, accepts caller-supplied external evidence, reuses `chem_compute_lit` source-quality gates, delegates implemented VASP recommendations, and blocks unsupported engine recommendations without fabricating settings. It does not invoke host web search, write files, submit jobs, bypass C2 MethodDecision, or promote final inputs. |
| TASK-0070 | Add MLIP MCP runtime wrapper and public-weight routing | assistant | completed | P1 | developer-tooling, mcp-integration, mlip, remote-ops | authorized yzw-cluster CPU runtime install/probe only; no Slurm, GPU, model training, product artifact promotion, or scientific acceptance | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, COMPUTE_RUN_REGISTRY | Completed in `INIT-0108`; `chem-mlip` now exposes CPU MLIP prescreen model selection, scoring, short relaxation, batch manifest/run/status/collect, and agreement-summary tools for CHGNet, SevenNet, and MatterSim, backed by public installed checkpoints under `/home/gengzi/yzw/mlip_runtime` and authorization-gated remote operations. |
| TASK-0071 | Repoint Chem Compute MCP wrapper protocol Python to managed B-drive env | assistant | completed | P1 | developer-tooling, mcp-integration, local-runtime | local MCP installer/config/pre-commit smoke only; no scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY | Completed in `INIT-0109`; local Chem Compute MCP installer now embeds the selected `-ProtocolPython` into generated `chem-*.ps1` wrappers, and local pre-commit hooks route `uv run` through the managed B-drive Python environment while preserving C-drive `.codex\mcp` and project `tools\mcp` locations. |
| TASK-0072 | Optimize fast-start context and B-drive runtime routing | assistant | completed | P1 | developer-tooling, execution-system, local-runtime | no scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, COMPONENT_REGISTRY | Completed in `INIT-0110`; added `tools/start_task_context.py`, made the execution protocol use design KB + code graph + Serena as the default fast-start path, removed active D-drive Python defaults from MCP/tooling routes, and moved design-tree maintenance to tiered synchronization. |
| TASK-0073 | Auto-refresh fast-start code navigation indexes | assistant | completed | P1 | developer-tooling, execution-system, local-runtime | no scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY | Completed in `INIT-0111`; `tools/start_task_context.py` now runs code-review-graph incremental update by default, offers optional daemon watcher startup, refreshes Serena target-file indexes for the current design task, and keeps full graph/Serena project rebuilds explicit. |
| TASK-0074 | Harden OSS reuse gate in fast-start and repo contracts | assistant | completed | P1 | developer-tooling, execution-system, reuse-governance | no scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER | Completed in `INIT-0112`; `tools/start_task_context.py` now emits an OSS reuse gate with required search scope, ledger path, and task closeout blocker, and `tools/verify_repo_contracts.py` verifies that OSS reuse policy, PR template, ledger structure, and fast-start hook remain wired. |
| TASK-0075 | Harden fast-start freshness and audit-task routing | assistant | completed | P1 | developer-tooling, execution-system, capability-governance | no scientific compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, OSS_REUSE_LEDGER | Completed in `INIT-0113`; `tools/start_task_context.py` now separates code-graph metadata head matching from graph-content freshness, avoids default full rebuilds after zero-change incremental checks, and treats no-product-code audit tasks as process-only for OSS gate routing. |
| TASK-0076 | Add ResearchDecisionPackage-gated local execution readiness package | assistant | completed | C2-core-ops | campaign, ops, core-contracts, taskcenter, state-explanation, artifact-provenance, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0116`; ops now exposes `LocalExecutionReadinessPackageModel` and `build_local_execution_readiness_package`, aggregating ResearchDecisionPackage/CampaignSpec/TaskGraph refs, TaskCenter admission, StateExplanation, authorization refs, artifact/provenance/evidence expectation refs, qualification ceilings, blockers, and next actions into one L3 fixture-local readiness object. It emits no runner dispatch, final input, persistent store write, real compute, claim release, final success, scientific conclusion, or capability promotion. |
| TASK-0077 | Bind TaskCenter readiness into campaign dry-run receipt | assistant | completed | C2-campaign-ops | campaign, ops, taskcenter, evidence-boundary, CLI-observability | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0118`; campaign dry-run receipts now carry optional externally supplied ops readiness objects, mirror a whitelisted readiness metadata subset into evidence, and serialize supplied readiness in the CLI helper while preserving no runner dispatch, no final input approval, no store write, no claim release, no real compute, and no capability promotion. |
| TASK-0078 | Add VASP task family intake decision slice | assistant | completed | VASP-mainline | vasp, task-family, research-decision-chain, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0119`; `chem_compute_vasp` now exposes a pure `VaspTaskFamilyIntakeRequest` -> `VaspTaskFamilyDecision` classifier with supported-family, review-required, unsupported, required-input-role, rejected-remote-execution, P0, fixture-only, and forbidden-output boundaries. It emits no VASP input compile, filesystem input write, TaskGraph creation, runner dispatch, remote submit, final input approval, claim release, scientific conclusion, or capability promotion. |
| TASK-0079 | Add VASP input preview compile receipt | assistant | completed | VASP-mainline | vasp, input-preview, research-decision-chain, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0120`; `chem_compute_vasp` now exposes a pure `VaspInputPreviewRequest` -> `VaspInputPreviewReceipt` compiler that emits planned INCAR/KPOINTS/POSCAR/POTCAR role previews with no run directory, no file writes, no runner dispatch, no final input approval, no claim release, no scientific conclusion, and no capability promotion. |
| TASK-0080 | Bind VASP input preview receipt into campaign dry-run observability | assistant | completed | VASP-mainline | campaign, vasp, input-preview, evidence-boundary, CLI-observability | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0121`; campaign dry-run receipts now carry optional externally supplied VASP input preview receipts, mirror a whitelisted preview metadata subset into evidence, and serialize supplied preview receipts in the CLI helper while preserving no campaign-side VASP compilation, no final input approval, no file writes, no runner dispatch, no real compute, no claim release, and no capability promotion. |
| TASK-0081 | Bridge ResearchDecisionPackage TaskGraph objects to VASP input preview | assistant | completed | VASP-mainline | campaign, vasp, input-preview, research-decision-chain, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0122`; campaign now exposes a bridge that validates real `ResearchDecisionPackageModel`, `CampaignSpecModel`, `WorkflowGraph`, method/modeling/parameter decision, and `VaspTaskFamilyDecision` objects before calling the existing VASP input-preview compiler, without final input rendering, POTCAR selection, file writes, runner dispatch, stores, claim release, real compute, or capability promotion. |
| TASK-0082 | Gate ResearchDecisionPackage VASP preview bridge with TaskCenter readiness | assistant | completed | VASP-mainline | campaign, ops, vasp, input-preview, taskcenter-readiness, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0123`; campaign now exposes a readiness-gated bridge that validates an admitted local TaskCenter readiness object and matching ResearchDecisionPackage/CampaignSpec/TaskGraph/task-node/authorization refs before delegating to the existing VASP preview compiler, without importing ops production code, duplicating TaskCenter admission logic, final input rendering, POTCAR selection, file writes, runner dispatch, stores, claim release, real compute, or capability promotion. |
| TASK-0083 | Bind readiness-gated VASP preview into campaign dry-run receipts | assistant | completed | VASP-mainline | campaign, vasp, input-preview, taskcenter-readiness, evidence-boundary, CLI-observability | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0124`; campaign dry-run orchestration and the CLI payload helper can consume an already-built `VaspPreviewReadinessGateRequest`, compile the existing readiness-gated VASP preview receipt, and expose both readiness and preview metadata in the existing receipt/evidence/CLI path without creating TaskCenter admissions, importing ops production logic, rendering final inputs, writing files, dispatching runners, releasing claims, real compute, or capability promotion. |
| TASK-0084 | Add no-op runner admission preview receipt | assistant | completed | C2-runner-admission | core, campaign, cli, runner, authorization, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0125`; core now exposes `NoOpRunnerAdmissionPreview` and `preview_no_op_runner_admission`, `execute_authorized_no_op_run` records the preview and blocks before handle creation when admission gates fail, and campaign/CLI dry-run payloads expose a `runner_admission` object while preserving no dispatch approval, no external compute, no persistent writes, no final inputs, no claim release, and no capability promotion. |
| TASK-0085 | Add local execution evidence package preview | assistant | completed | C2-evidence-package | core, campaign, cli, artifact-provenance, evidence-boundary, runner-admission, taskcenter-readiness | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0126`; core dry-run evidence packets now carry local context refs/metadata, campaign dry-run receipts build a no-write `local_evidence_package` from no-op run artifact/provenance refs plus runner admission/parser replay/readiness/VASP preview context, and CLI payloads expose packet/evidence/artifact/provenance/context refs, boundary flags, and limitations without artifact/provenance/evidence store writes, runner dispatch, final inputs, claim release, real compute, scientific acceptance, or capability promotion. |
| TASK-0086 | Add VASP input text compile preview | assistant | completed | VASP-mainline | vasp, input-preview, text-preview, research-decision-chain, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0127`; `chem_compute_vasp` preview receipts now carry fixture-local no-write INCAR/KPOINTS/POSCAR text previews and keep POTCAR as `selection_required` with no rendered content, while preserving no final input approval, file writes, run directory, runner dispatch, store writes, claim release, real compute, scientific acceptance, or capability promotion. |
| TASK-0087 | Bind VASP preview receipt into no-write materialized input bundle preview | assistant | completed | VASP-mainline | vasp, input-preview, materialized-input-bundle, research-decision-chain, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0128`; `chem_compute_vasp` now exposes a pure helper that converts an existing `VaspInputPreviewReceipt` into a no-write `MaterializedInputBundle` preview using current receipt role metadata and boundary refs, without final input approval, POTCAR selection/content rendering, file writes, run directory creation, runner dispatch, store writes, claim release, real compute, scientific acceptance, or capability promotion. |
| TASK-0088 | Bind VASP preview bundle into campaign dry-run observability | assistant | completed | VASP-mainline | campaign, vasp, input-preview, materialized-input-bundle, local-evidence, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0129`; campaign dry-run receipts now carry optional no-write `vasp_input_bundle_preview` metadata derived from an existing or readiness-gated `VaspInputPreviewReceipt`, mirror the bounded summary into evidence/local evidence/CLI payloads, and keep the runner-owned `input_bundle` unchanged without final input approval, POTCAR selection/content rendering, file writes, run directory creation, runner dispatch, store writes, claim release, real compute, scientific acceptance, or capability promotion. |
| TASK-0089 | Add VASP input materialization readiness gate | assistant | completed | VASP-mainline | vasp, input-preview, materialized-input-bundle, final-input-gate, potcar-policy, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0130`; `chem_compute_vasp` now exposes a pure `VaspInputMaterializationReadiness` gate over existing no-write preview bundles, reporting final-input approval, POTCAR policy/content, and filesystem authorization blockers while preserving no final input approval, no POTCAR selection/content rendering, no file writes, no run directory creation, no runner dispatch, no store writes, no claim release, no real compute, no scientific acceptance, and no capability promotion. |
| TASK-0090 | Add VASP input materialization authorization preview | assistant | completed | VASP-mainline | vasp, input-preview, materialized-input-bundle, authorization, final-input-gate, potcar-policy, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0131`; `chem_compute_vasp` now exposes a pure `VaspInputMaterializationAuthorizationPreview` over existing readiness plus core `ComputeAuthorization`/`GateResult`, checking the future `vasp.input.materialize` command scope while preserving blocked final-input/POTCAR gates, no filesystem materialization, no POTCAR content rendering, no runner admission/dispatch, no store write, no real compute, no scientific acceptance, and no capability promotion. |
| TASK-0091 | Expose VASP materialization authorization preview in campaign dry-run observability | assistant | completed | VASP-mainline | campaign, vasp, input-preview, materialization-authorization, local-evidence, cli, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0134`; campaign dry-run receipts and CLI payloads now carry optional externally supplied `vasp_materialization_authorization_preview` metadata into evidence and local-evidence context while preserving no final input approval, no POTCAR selection/content rendering, no filesystem materialization, no run directory creation, no runner dispatch, no store write, no real compute, no scientific acceptance, and no capability promotion. |
| TASK-0092 | Derive VASP materialization authorization preview inside campaign dry-run | assistant | completed | VASP-mainline | campaign, vasp, input-preview, materialization-authorization, local-evidence, cli, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0135`; campaign dry-run now derives a no-write VASP materialization authorization preview from an existing or readiness-gated VASP preview plus a supplied materialization `ComputeAuthorization`, rejects ambiguous supplied-and-derived inputs, requires a preview path before derivation, and preserves no final input approval, no POTCAR selection/content rendering, no filesystem materialization, no run directory creation, no runner dispatch, no store write, no real compute, no scientific acceptance, and no capability promotion. |
| TASK-0093 | Add VASP final input materialization preflight package | assistant | completed | VASP-mainline | vasp, input-preview, final-input-gate, materialization-preflight, potcar-policy, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0136`; `chem_compute_vasp` now exposes a pure `VaspFinalInputMaterializationPreflight` and builder that composes the existing no-write preview bundle, materialization readiness, and materialization authorization preview into one auditable final-input/materialization preflight package while preserving blocked final-input/POTCAR gates, no filesystem materialization, no POTCAR content rendering, no runner admission/dispatch, no store write, no real compute, no scientific acceptance, and no capability promotion. |
| TASK-0094 | Bind VASP final input materialization preflight into campaign dry-run observability | assistant | completed | VASP-mainline | campaign, vasp, input-preview, materialization-preflight, local-evidence, cli, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0137`; campaign dry-run now derives a no-write VASP final input materialization preflight from a resolved VASP preview plus materialization `ComputeAuthorization`, exposes it on receipt/evidence/local-evidence/CLI payloads, and continues to expose the nested materialization authorization preview while preserving no final input approval, no POTCAR selection/content rendering, no filesystem materialization, no run directory creation, no runner dispatch, no store write, no real compute, no scientific acceptance, and no capability promotion. |
| TASK-0095 | Gate VASP final input preflight against runner admission in campaign dry-run | assistant | completed | VASP-mainline | campaign, vasp, runner-admission, materialization-preflight, local-evidence, cli, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0139`; campaign dry-run now emits an evidence-visible gate comparing the VASP final-input/materialization preflight task with the local no-op runner admission task, exposes it in evidence/local-evidence/CLI payloads, and blocks mismatches while preserving no final input approval, no file writes, no run directory creation, no runner dispatch, no store write, no real compute, no scientific acceptance, and no capability promotion. |
| TASK-0096 | Align readiness-gated VASP preview task ref with TaskGraph node | assistant | completed | VASP-mainline | campaign, vasp, taskcenter-readiness, taskgraph, runner-admission, materialization-preflight, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0140`; readiness-gated VASP preview compilation now uses the validated domain TaskGraph node ID as the preview/preflight task ref, so the campaign dry-run preflight-to-runner admission gate can pass for aligned TaskGraph tasks and still preserves no final input approval, no file writes, no run directory creation, no runner dispatch, no store write, no real compute, no scientific acceptance, and no capability promotion. |
| TASK-0097 | Build ComputeAuthorization from authorization ticket | assistant | completed | core-authorization | core, authorization, runner-admission, taskcenter-readiness, execution-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0141`; core authorization now exposes a pure bridge from an issued authorization ticket to `ComputeAuthorization`, preserving command scope, runner profiles, resource limits, expiry, and stop conditions so readiness/admission slices can reuse ticket objects before no-op execution previews without creating stores, runners, remote submission, real compute, claim release, or capability promotion. |
| TASK-0098 | Add structure source provider catalog MCP dry-run | assistant | completed | MCP-structure-source | mcp-integration, structure, source-governance, evidence-boundary | no real compute; no live provider calls | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, SOURCE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in `INIT-0142`; `chem-structure` now exposes source-provider catalog and source-record dry-run/fixture replay tools for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB. Outputs expose source metadata, secret env var names/existence only, missing-required-secret blockers, source-quality ceiling, fixture hashes, and conversion-readiness blockers without live API calls, canonicalization, final inputs, real compute, secret value exposure, or capability promotion. |
| TASK-0099 | Admit no-op runner directly from authorization ticket | assistant | completed | core-runner | core, authorization, runner-admission, execution-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0143`; core no-op runner now exposes ticket-backed admission preview and local no-op execution helpers that reuse the existing ticket-to-`ComputeAuthorization` bridge before the existing runner gates, so issued tickets can enter local admission evidence without caller-side DTO construction and without stores, TaskCenter mutation, remote submission, real compute, claim release, or capability promotion. |
| TASK-0100 | Admit campaign dry-run from authorization ticket | assistant | completed | campaign-mainline | campaign, core, authorization, runner-admission, execution-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0144`; campaign dry-run specs can now carry an issued runner authorization ticket plus explicit operator/purpose, and orchestration routes that ticket through the core ticket-backed no-op runner helper when no hand-built `ComputeAuthorization` is supplied, preserving old authorization-object calls while avoiding caller-side DTO construction, stores, TaskCenter mutation, remote submission, real compute, claim release, or capability promotion. |
| TASK-0101 | Add structure source provider live metadata adapters | assistant | completed | MCP-structure-source | mcp-integration, structure, source-governance, live-provider, evidence-boundary | live public/API metadata calls only; no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, SOURCE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, RISK_REGISTER | Completed in `INIT-0145`; `chem-structure` source-record resolution now supports `mode=live` for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB. Live adapters perform bounded metadata calls, hash provider responses, record status/content metadata, read Materials Project and NOMAD credentials only from environment variables, expose no secret values or raw content previews, and preserve no source artifact persistence, canonicalization, conversion receipts, engine preflight approval, final inputs, real compute, claim release, or capability promotion. |
| TASK-0102 | Admit CLI campaign dry-run from authorization ticket | assistant | completed | cli-mainline | cli, campaign, authorization, runner-admission, execution-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0146`; campaign CLI dry-run payload construction can now accept an issued runner authorization ticket plus explicit operator/purpose and pass it through the campaign ticket-backed dry-run path, so public dry-run receipts can show ticket-backed local runner admission evidence without caller-side `ComputeAuthorization` construction, stores, TaskCenter mutation, remote submission, real compute, claim release, or capability promotion. |
| TASK-0103 | Add MCP structure package handoff gate for VASP safe-submit | assistant | completed | MCP-structure-handoff | mcp-integration, structure, vasp, conversion-receipt, lineage, submit-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0147`; `chem-structure` now emits a bounded structure preparation package with source artifact, canonical object, conversion receipt, lineage, and task-family gate refs, slab generation fails closed instead of writing fallback candidates when construction cannot be verified, and `submit_canonical_vasp_task` blocks structure-sensitive submissions that lack the required structure package refs or passing task-family structure gate. |
| TASK-0104 | Gate VASP safe-submit on C2 decision refs or manual reproduction contract | assistant | completed | MCP-vasp-submit-decision-gate | mcp-integration, vasp, research-decision, parameter-decision, manual-reproduction, submit-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0148`; `submit_canonical_vasp_task` now blocks final-ish VASP submissions unless they carry ResearchDecisionPackage, MethodDecision, ModelingDecision, and ParameterDecisionSet refs or an explicit manual reproduction contract with user parameter/source refs, qualification ceiling, and no auto-upgrade permission. Submit provenance records the selected decision source. |
| TASK-0105 | Gate VASP safe-submit on input bundle and materialization preflight refs | assistant | completed | MCP-vasp-submit-input-bundle-gate | mcp-integration, vasp, input-bundle, materialization-preflight, submit-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0149`; `submit_canonical_vasp_task` now blocks scheduler submission unless bounded input bundle/materialization preflight refs are present and the input bundle gate status is passing. Submit provenance records the input bundle gate, while preserving no persistent ref resolution, no final input approval, no POTCAR content, no filesystem materialization, no real compute, and no capability promotion. |
| TASK-0106 | MCP forced-closure checkpoint batch for VASP/Gaussian/MD/structure boundaries | assistant | completed | MCP-forced-closure-checkpoint | mcp-integration, vasp, gaussian, md, structure, result-qualification, readiness-gate, builder-receipt, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0150`; MCP now closes multiple direct bypasses in one batch: VASP acceptance blocks parser/postprocess success without result-qualification refs and a passing convergence gate, Gaussian submit-ready paths block missing canonical molecule and charge/spin readiness refs, MD analysis blocks missing topology/force-field/method-profile/sampling refs while MD engine/probe payloads expose non-promotable evidence ceilings, and structure builders emit candidate receipts, lineage, fingerprints, and selection policies. No real compute, SSH/SLURM, remote mutation, final input approval, persistent ref resolution, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0107 | MCP source-artifact and submit-gate verification checkpoint | assistant | completed | MCP-source-submit-checkpoint | mcp-integration, structure, vasp, source-artifact, canonical-package, submit-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0151`; `chem-structure` source records can explicitly write bounded local source artifact snapshots and `structure_prepare_canonical_package` can consume that snapshot path into a canonical package/handoff manifest. VASP safe-submit now blocks bare structure-package ref strings and verifies supplied refs against a compact structure package summary before scheduler submission. This is not full MCP final completion: no SSH/SLURM, remote mutation, final input approval, POTCAR content, persistent source/canonical store, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0108 | MCP VASP input-bundle/POTCAR submit-handoff checkpoint | assistant | completed | MCP-input-potential-submit-checkpoint | mcp-integration, vasp, input-bundle, materialization-preflight, potcar, submit-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0152`; `vasp_input_bundle_compile` now emits a submit handoff containing machine-checkable input file hashes/sizes, bounded materialization-preflight refs, and a redacted POTCAR order/hash/size summary. `submit_canonical_vasp_task` now rejects bare input-bundle refs, mismatched local input hashes/sizes, POTCAR order mismatches, claimed final-input/materialization permission, or any POTCAR content preview. This is still not full MCP final completion: no final VASP input approval, POTCAR content handling, SSH/SLURM, real compute, persistent ref resolution, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0109 | MCP CIF source artifact to canonical/domain-readiness checkpoint | assistant | completed | MCP-cif-canonical-readiness-checkpoint | mcp-integration, structure, source-artifact, canonical-package, conversion-receipt, domain-readiness, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0153`; CIF source artifact snapshots now canonicalize through the managed `pymatgen` runtime into bounded POSCAR handoffs, with conversion rule/backend/hash metadata and a domain-readiness aggregate that binds source snapshot quality, canonicalization, conversion receipt, lineage, and task-family gate status. Missing source snapshots now BLOCK even when a loose structure path is supplied. This is not full MCP final completion: no persistent product artifact store, final input approval, SSH/SLURM, real compute, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0110 | MCP multi-engine submit/readiness bypass hardening batch | assistant | completed | MCP-multi-engine-readiness-hardening | mcp-integration, md, gaussian, system-readiness, molecule-source, submit-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0154`; MD MCP now blocks execution-style use unless system, topology, coordinates, force-field, box, and backend-profile refs are present, while still blocking trajectory readiness without a trajectory ref. Gaussian submit readiness now requires either a canonical molecule ref or a complete manual molecule source contract plus charge/spin readiness, and missing molecule source blockers propagate to submit-ready output. This is not full MCP final completion: no long-term product artifact store, final input approval, SSH/SLURM real submit, real compute, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0111 | MCP VASP audit forced structure-preflight batch | assistant | completed | MCP-vasp-audit-structure-preflight | mcp-integration, vasp, structure-preflight, audit-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0155`; VASP compute-task audit now automatically runs structure preflight for structure-sensitive families instead of relying on callers to pass `structure_preflight=true`, and VASP safe-submit now consumes that task-family structure preflight as a hard pre-submit blocker. Adsorption jobs missing adsorbate indices now block at audit and submit entry points. This is not full MCP final completion: no persistent product artifact store, final input approval, SSH/SLURM real submit, real VASP run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0112 | MCP VASP result/provenance chain consistency gate | assistant | completed | MCP-vasp-result-provenance-chain-gate | mcp-integration, vasp, result-qualification, submit-provenance, structure-package, input-bundle, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0156`; VASP result qualification now rejects mismatched structure/input/method handoff refs, VASP submit preflight now blocks mismatched structure/input/decision chains before any scheduler fixture submission, and submit provenance now records the structure preflight, structure package, input bundle, decision source, and chain-consistency gate. This is not full MCP final completion: no persistent product artifact store, final input approval, SSH/SLURM real submit, real VASP run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0113 | MCP side-effect authorization hardening batch | assistant | completed | MCP-side-effect-authorization | mcp-integration, vasp, gaussian, authorization, remote-mutation, local-file-write, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0157`; VASP restart/POTCAR writes and Gaussian remote checkpoint/rehome side-effect helpers now block without authorization before local write, remote write, or scheduler rehome execution paths. This is not full MCP final completion: no persistent artifact store, final input approval, SSH/SLURM real submit, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0114 | MCP real-run planning and parameter-reason gates | assistant | completed | MCP-real-run-planning-parameter-gates | mcp-integration, router, vasp, gaussian, parameter-reasons, neb, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0158`; the router now lists the required real-compute sequence for VASP/Gaussian without executing side effects, VASP/Gaussian now block missing critical parameter reasons, and VASP NEB endpoint mismatches block before submit-style use. This is not full MCP final completion: no persistent artifact store, final input approval, SSH/SLURM real submit, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0115 | MCP real-run lifecycle facade batch | assistant | completed | MCP-real-run-lifecycle-facade | mcp-integration, router, remote-status, remote-preview, collect-parse-qualify, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0159`; the router now exposes unified VASP/Gaussian lifecycle facade tools for status, bounded preview, collect, parse, and qualify routing while preserving target tool authorization behavior and explicit non-promotion boundaries. This is not full MCP final completion: no persistent artifact store, final input approval, unauthorized SSH/SLURM real submit, real engine run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0116 | MCP real-run record/cancel facade batch | assistant | completed | MCP-real-run-record-cancel-facade | mcp-integration, router, authorization-record, cancel-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0160`; the router now exposes execution-record and cancel facades that plan by default, delegate to existing authorization/remote tools only when explicitly executed, block unsupported cancel engines, and keep record/cancel success separate from scientific success. This is not full MCP final completion: no persistent artifact store, final input approval, unauthorized SSH/SLURM real cancel, real engine run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0117 | MCP real-run preflight/submit facade batch | assistant | completed | MCP-real-run-preflight-submit-facade | mcp-integration, router, vasp, gaussian, submit-gate, authorization, evidence-boundary | no unauthorized real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0161`; the router now exposes planned-by-default VASP/Gaussian real-run preflight and submit facades, delegates only to existing domain tools when explicitly executed, propagates missing-authorization blockers, and returns standard MCP acceptance gaps for unsupported lifecycle tools such as Gaussian collect and VASP cancel. This is not full MCP final completion: no persistent artifact store, final input approval, unauthorized SSH/SLURM submit, real engine run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0118 | MCP real-run Gaussian collect and transfer authorization hardening | assistant | completed | MCP-real-run-collect-authorization | mcp-integration, router, gaussian, vasp, remote-transfer, authorization, evidence-boundary | no unauthorized real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0162`; the router now routes Gaussian real-run collection to the existing Gaussian output collector instead of reporting it as missing, supports local Gaussian collection smoke with hashes/manifests, and blocks VASP/Gaussian remote artifact transfer through the unified real-run collect facade unless an authorization ticket is supplied. This is not full MCP final completion: no persistent artifact store, final input approval, unauthorized remote transfer, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0119 | MCP real-run parser backend receipt hardening | assistant | completed | MCP-real-run-parser-receipts | mcp-integration, router, gaussian, vasp, parser-backend, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0163`; the router now returns a parser-backend receipt for real-run parse calls, Gaussian can explicitly route text-summary vs cclib-backed fchk parsing, and unknown Gaussian parser requests block with a standard MCP acceptance gap. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0120 | MCP real-run status evidence completeness hardening | assistant | completed | MCP-real-run-status-evidence | mcp-integration, router, vasp, gaussian, scheduler-progress, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0164`; the router now marks real-run status evidence as complete only when scheduler evidence and engine progress evidence are both observed, returns `REVIEW` for scheduler-only status, and returns `BLOCK` when no status evidence is available. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0121 | MCP real-run qualification blocker propagation | assistant | completed | MCP-real-run-qualification-propagation | mcp-integration, router, vasp, gaussian, result-qualification, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0165`; the router now propagates rejected, blocked, failed, or unknown real-run qualification results instead of returning outer `ok` just because the target tool call succeeded. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0122 | MCP real-run parse input and exception blockers | assistant | completed | MCP-real-run-parse-blockers | mcp-integration, router, gaussian, vasp, parser-boundary, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0166`; the router now blocks missing parser inputs before delegation and converts delegated target-tool exceptions into structured `BLOCK` responses instead of crashing or reporting parser success. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0123 | MCP real-run collect missing-output blockers | assistant | completed | MCP-real-run-collect-blockers | mcp-integration, router, gaussian, remote-transfer, collect-boundary, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0167`; Gaussian local collect and the real-run collect facade now block missing source directories or zero collected outputs instead of returning success with an empty manifest. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0124 | MCP real-run record authorization path blocker | assistant | completed | MCP-real-run-record-blockers | mcp-integration, router, authorization, execution-record, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0168`; the real-run record facade now blocks `execute=true` record writes when the authorization ticket path is missing, instead of letting a generic target exception hide the reason. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0125 | MCP real-run cancel authorization path blocker | assistant | completed | MCP-real-run-cancel-blockers | mcp-integration, router, gaussian, cancel-gate, authorization, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0169`; the real-run cancel facade now blocks `execute=true` Gaussian cancel requests when an explicit authorization ticket path is missing, before reaching remote scheduler mutation tools. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0126 | MCP real-run submit authorization path blocker | assistant | completed | MCP-real-run-submit-blockers | mcp-integration, router, vasp, gaussian, submit-gate, authorization, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0170`; the real-run submit facade now blocks `execute=true` VASP/Gaussian submit requests when an explicit authorization ticket path is missing, before reaching scheduler submit tools. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0127 | MCP real-run collect authorization path blocker | assistant | completed | MCP-real-run-collect-auth-path-blockers | mcp-integration, router, vasp, gaussian, remote-transfer, collect-gate, authorization, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0171`; the real-run collect facade now blocks `execute=true` VASP/Gaussian remote collection requests when an explicit authorization ticket path is missing, before reaching remote artifact transfer tools. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0128 | MCP real-run status target-tool exception blocker | assistant | completed | MCP-real-run-status-exception-blockers | mcp-integration, router, vasp, gaussian, remote-monitoring, status-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0172`; the real-run status facade now blocks delegated scheduler/progress tool failures instead of downgrading them to partial evidence review. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0129 | MCP real-run preflight and submit failed-result blockers | assistant | completed | MCP-real-run-preflight-submit-result-blockers | mcp-integration, router, vasp, gaussian, preflight-gate, submit-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0173`; the real-run preflight and submit facades now block target tools that return failed/error/rejected statuses even when the target tool call itself returns normally. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0130 | MCP real-run collect failed-result side-effect boundary | assistant | completed | MCP-real-run-collect-side-effect-boundary | mcp-integration, router, vasp, gaussian, remote-transfer, collect-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0174`; the real-run collect facade now keeps remote-transfer and generic side-effect flags false when the delegated collect tool returns a failed/error result. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0131 | MCP real-run preview failed-result boundary | assistant | completed | MCP-real-run-preview-result-boundary | mcp-integration, router, vasp, gaussian, remote-read, preview-gate, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0175`; the real-run preview facade now keeps read-only preview execution false when the delegated preview tool returns a failed/error result. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0132 | MCP real-run cancel no-ticket pre-delegation blocker | assistant | completed | MCP-real-run-cancel-auth-boundary | mcp-integration, router, gaussian, cancel-gate, authorization, side-effect-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0176`; the real-run cancel facade now blocks missing authorization tickets before delegating to the remote scheduler cancel tool. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, real scheduler cancellation, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0133 | MCP real-run preview remote-read authorization blocker | assistant | completed | MCP-real-run-preview-auth-boundary | mcp-integration, router, vasp, gaussian, remote-read, preview-gate, authorization, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0177`; the real-run preview facade now blocks remote log/file preview execution without an authorization ticket before delegating to remote read tools. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, remote SSH read, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0134 | MCP real-run status remote-read authorization blocker | assistant | completed | MCP-real-run-status-auth-boundary | mcp-integration, router, vasp, gaussian, remote-read, status-gate, authorization, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0178`; the real-run status facade now blocks remote scheduler/progress status reads without an authorization ticket before delegating to remote status tools. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, remote SSH read, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0135 | MCP real-run submit no-ticket pre-delegation blocker | assistant | completed | MCP-real-run-submit-auth-boundary | mcp-integration, router, vasp, gaussian, submit-gate, authorization, side-effect-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0179`; the real-run submit facade now blocks VASP/Gaussian submit execution without an authorization ticket before delegating to submit tools. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, remote scheduler submission, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0136 | MCP real-run VASP preflight remote-read authorization blocker | assistant | completed | MCP-real-run-preflight-auth-boundary | mcp-integration, router, vasp, preflight-gate, remote-read, authorization, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0180`; the real-run VASP preflight facade now blocks non-fixture remote preflight reads without an authorization ticket before delegating to the VASP preflight tool. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, remote SSH read, remote scheduler submission, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0137 | MCP real-run Gaussian preflight remote-environment gate | assistant | completed | MCP-real-run-gaussian-preflight-environment | mcp-integration, router, gaussian, preflight-gate, remote-environment, authorization, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0181`; the real-run Gaussian preflight facade now requires authorization before remote module/scratch environment checks and, when authorized, combines submit-readiness with module and scratch checks before reporting preflight `ok`. This is not full MCP final completion: no persistent artifact store, final input approval, real Gaussian run, remote SSH validation, remote scheduler submission, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0138 | MCP real-run qualification input-evidence gate | assistant | completed | MCP-real-run-qualification-evidence-boundary | mcp-integration, router, vasp, gaussian, qualify-gate, parser-collect-boundary, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0182`; the real-run qualification facade now blocks execute-mode result qualification when no collected output evidence, parsed result reference, log/path input, or explicit gate input is present, before delegating to engine result gates. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, remote SSH validation, remote scheduler submission, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0139 | MCP real-run execution-record evidence gate | assistant | completed | MCP-real-run-record-evidence-boundary | mcp-integration, router, authorization, record-gate, job-artifact-outcome-boundary, evidence-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0183`; the real-run record facade now blocks execute-mode execution records without scheduler job id, artifact ids, and outcome or return-code evidence before writing authorization execution records. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, remote SSH validation, remote scheduler submission, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0140 | MCP real-run Gaussian plan qualification step | assistant | completed | MCP-real-run-plan-qualification-boundary | mcp-integration, router, gaussian, lifecycle-plan, qualification-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0184`; the real-run Gaussian operator plan now lists result qualification after parsing and before execution recording, so normal termination or parser success is not presented as the end of the lifecycle. This is not full MCP final completion: no persistent artifact store, final input approval, real VASP/Gaussian run, remote SSH validation, remote scheduler submission, evidence packet construction, claim release, scientific acceptance, or capability promotion was added. |
| TASK-0141 | MCP Gaussian real remote smoke closure batch | assistant | completed | MCP-gaussian-real-remote-smoke | mcp-integration, gaussian, remote-transfer, remote-cluster, authorization, real-compute, evidence-boundary | authorized yzw-cluster Gaussian short smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, COMPUTE_RUN_REGISTRY, RISK_REGISTER | Completed in `INIT-0185`; MCP-only Gaussian H2 single-point smoke reached stage, submit, status/log preview, collect, parse, qualify, and record. First job `41241` failed and exposed a Gaussian input terminator bug; renderer was fixed and retry job `41242` completed with `sacct` `COMPLETED ExitCode=0:0`, collected manifest `runs/TASK-0141/mcp_gaussian_h2_sp_20260709/collected_41242/gaussian_collect_manifest.json`, parser `normal_termination=true`, qualification `PASS`, and authorization/compute-run records. This is operator execution evidence only: no persistent artifact store, final input approval, evidence packet construction, claim release, scientific acceptance, publication readiness, VASP closure, or capability promotion was added. Remaining MCP gaps: preflight manifest/work-root mismatch, preview execute schema ticket propagation, and qualification evidence-ref schema exposure. |
| TASK-0142 | MCP VASP real remote smoke closure batch | assistant | completed | MCP-vasp-real-remote-smoke | mcp-integration, vasp, structure, remote-transfer, remote-cluster, authorization, real-compute, evidence-boundary | authorized yzw-cluster VASP short smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, COMPUTE_RUN_REGISTRY, RISK_REGISTER | Completed in `INIT-0186`; MCP-only Si relax smoke reached plan/input/materialize, parameter reason gate, authorization-gated stage, submit job `41249`, scheduler plus VASP progress status, collect, parse, basic VASP acceptance, and execution record. Evidence: authorization ticket `examples/compute_authorizations/auth.mcp-vasp-si-relax-smoke-20260709.yaml`, job `41249` `sacct` `COMPLETED ExitCode=0:0`, collected artifacts under `B:\Chem_Compute\work\TASK-0142\mcp_vasp_si_relax_20260709\collected_41249`, parser outputs ok, `vasp_acceptance_check` accepted/converged, and compute-run registry row `TASK-0142-vasp-si-relax-smoke-41249`. `vasp_acceptance_by_family` remained rejected because product-level result refs are absent; no product claim release, publication readiness, final-input approval, artifact promotion, scientific acceptance, VASP capability promotion, cleanup/delete/cancel, or product evidence packet was added. |
| TASK-0143 | MCP remote authorization semantic ticket scope hardening | assistant | completed | MCP-authorization-semantic-scope | mcp-integration, authorization, remote-transfer, remote-cluster, vasp, side-effect-boundary | no real compute; local fixture/MCP smoke only | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, RISK_REGISTER | Completed in `INIT-0187`; file-backed MCP authorization tickets are now checked for semantic scope before selected VASP remote stage/collect and VASP submit side effects: target, command/action, path scope including Windows paths with spaces, resource and walltime limits, expected artifacts, expiry, and stop condition. Inline token compatibility remains unchanged. This does not add real compute, remote mutation in tests, final input approval, artifact promotion, claim release, scientific acceptance, capability promotion, or full production authorization-store resolution. |
| TASK-0144 | MCP Slurm sbatch workdir wrapper repair | assistant | completed | MCP-scheduler-workdir-wrapper | mcp-integration, remote-cluster, scheduler, vasp, gaussian, md, side-effect-boundary | authorized yzw-cluster wrapper smoke only; no science compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, COMPUTE_RUN_REGISTRY | Completed in `INIT-0188`; generic MCP `remote_scheduler` now injects or preserves Slurm `--chdir`, infers workdir from an absolute submit script or explicit `workdir`, records `job_id/workdir/submission_wrapper`, and verifies `WorkDir`, `Command`, `StdOut`, and `StdErr` with `scontrol show job -o` after submit. Generic `remote_run_shell` now blocks bare `sbatch` and unsafe `cd ...; sbatch` submissions. `remote_job_detail` classifies command/workdir mismatches like historical jobs `41243/41244/41245` as `submission_wrapper_failure`, not VASP/science failure. Real yzw-cluster wrapper smokes submitted Gaussian module-probe job `41255` and MD/GROMACS module-probe job `41256` through MCP and verified `scontrol` `PASS`; both were then cancelled through MCP authorization. No VASP/Gaussian/MD scientific input defaults, claim release, publication readiness, artifact promotion, scientific acceptance, or capability promotion was added. |
| TASK-C2-001 | Implement ResearchQuestion intake gate | assistant | completed | C2 | research-decision, campaign, workflow-planning | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY | Completed in `INIT-0068`; campaign now exposes `ResearchQuestionModel` and `build_research_question_from_mission`, with fixture coverage for adsorption, diffusion, thermochemistry, defect stability, ML screening, and ambiguity blocking before any executable TaskGraph or final domain input. |
| TASK-LIT-001 | Add fixture-level source route and quality gate | assistant | completed | C2 | literature, source-governance, evidence-boundary | no live provider | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0069`; lit now exposes `SourceRoutePackage`, `SourceQualityGate`, `build_source_route_package`, and `evaluate_source_quality_gate` so background-only sources are rejected as parameter evidence before C2 context packaging. |
| TASK-C2-002 | Implement ResearchContextPackage source/tool evidence gate | assistant | completed | C2 | research-decision, literature, legacy-reuse, tool-audit | no live provider by default; live metadata smoke only when task authorizes it | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0070`; campaign now exposes `SourceNeedSet`, `ResearchContextPackageModel`, `infer_source_needs_for_research_question`, and `build_research_context_package`, separating background/method/parameter evidence and blocking method/parameter gaps before candidate workflows. |
| TASK-C2-003 | Implement CandidateWorkflowSet generation | assistant | completed | C2 | research-decision, campaign, cross-engine-planning | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY | Completed in `INIT-0071`; campaign now exposes `CandidateWorkflowModel`, `CandidateWorkflowSetModel`, and `generate_candidate_workflows`, producing multiple fixture-level route candidates for adsorption, diffusion, and thermochemistry while blocking evidence gaps and rejecting single-template automatic output. |
| TASK-C2-004 | Implement WorkflowScoreMatrix and selected/rejected route rationale | assistant | completed | C2 | research-decision, campaign, policy-gates | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY | Completed in `INIT-0072`; campaign now exposes `WorkflowScoreMatrixModel`, `score_candidate_workflows`, and `select_candidate_workflow`, scoring candidate routes across required dimensions while marking high-cost or scope-conflicting routes for human review without approving execution. |
| TASK-C2-005 | Implement MethodDecision ModelingDecision ParameterDecisionSet | assistant | completed | C2 | research-decision, method-selection, parameter-policy | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0073`; campaign now exposes `MethodDecisionModel`, `ModelingDecisionModel`, `ParameterDecisionSetModel`, and `select_method_and_parameters`, producing fixture-level method/modeling/parameter decisions with per-parameter provenance blockers and ML proposal-only validation boundaries. |
| TASK-C2-006 | Compile ResearchDecisionPackage to CampaignSpec and TaskGraph | assistant | completed | C2 | research-decision, campaign, workflow-dag | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY | Completed in `INIT-0074`; campaign now exposes `ResearchDecisionPackageModel`, `CampaignSpecModel`, and decision-gated compilers to CampaignSpec/core WorkflowGraph, with tests proving direct TaskGraph compilation without ResearchDecisionPackage is rejected. |
| TASK-CORE-001 | Implement authoritative state model seeds | assistant | completed | core-state | core-contracts, authoritative-state, task-graph-state | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0075`; core now exposes fixture-level Mission/Campaign/TaskGraph/TaskNode state models and pure builders, with tests for enum states, refs, edge refs, replan counts, qualification ceilings, and forbidden output absence. |
| TASK-CORE-002 | Implement authorization ticket model seeds | assistant | completed | core-authorization | core-contracts, authorization, side-effect-gates | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0076`; core now exposes fixture-level ApprovalRequest/ApprovalDecision/AuthorizationTicket model seeds and pure builders with side-effect-level validation, scoped grants, P4+ command-scope guards, expiration requirements, and forbidden-output tests proving no runner, remote submit, persistence, claim release, or capability promotion is emitted. |
| TASK-CORE-003 | Implement artifact provenance receipt model seeds | assistant | completed | core-artifact-provenance | core-contracts, artifact-provenance, evidence-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0077`; core now exposes fixture-level ArtifactReceipt/ProvenanceEvent model seeds and pure builders with SHA-256 integrity validation, local evidence ceilings, output-ref requirements, and forbidden-output tests proving no runner, remote submit, artifact/provenance store write, claim release, or capability promotion is emitted. |
| TASK-CORE-004 | Implement local state transition and explanation seeds | assistant | completed | core-statecenter | core-contracts, authoritative-state, state-explanation | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0081`; core now exposes fixture-level StateTransition/StateExplanation DTOs and pure builders so state consumers can record authoritative refs, previous/current state, blockers, warnings, next actions, evidence refs, qualification ceilings, and participant status without persistent state storage, event buses, projections, runners, final inputs, claims, or promotion. |
| TASK-KNOW-001 | Implement evidence and claim basics model seeds | assistant | completed | knowledge-evidence | knowledge, evidence-boundary, claim-boundary | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0078`; knowledge now exposes fixture-level EvidenceRecord/Claim model seeds and pure builders with evidence-level ceilings, artifact/provenance refs, evidence refs, and draft-only claim boundaries, without knowledge stores, claim release, accepted claims, or capability promotion. |
| TASK-OPS-001 | Implement repair admission and reentry model seeds | assistant | completed | ops-repair | ops, repair-boundary, state-reentry | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0079`; ops/core now expose fixture-level pure repair admission, repair attempt, and reentry decision records with bounded scope, qualification ceilings, approved/rejected reentry decisions, and forbidden-output tests proving no sandbox runtime, file patching, runner execution, claim release, capability promotion, or final success is emitted. |
| TASK-OPS-002 | Implement TaskCenter admission DTO gate | assistant | completed | ops-taskcenter | ops, taskcenter, authoritative-state, authorization, artifact-provenance | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0080`; ops now exposes a fixture-level TaskCenter admission request/result DTO and pure admission gate that consumes ResearchDecisionPackage-gated TaskGraph refs plus authorization/artifact/provenance/evidence expectation refs, emits admitted/blocked node readiness and next actions, and proves no persistent state, runner submission, final input, claim release, capability promotion, or final success is emitted. |
| TASK-OPS-003 | Bridge TaskCenter admission to state explanation | assistant | completed | ops-taskcenter | ops, taskcenter, state-explanation | no real compute | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, TASK_REGISTRY, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER | Completed in `INIT-0082`; ops now maps fixture-level TaskCenter admission records into core StateCenter explanation DTOs, preserving TaskGraph refs, blockers, next actions, evidence expectation refs, qualification ceiling, participant status, and forbidden-output boundaries without persistence, event publication, runner submission, execution approval, final input, claim release, or capability promotion. |

## Completed Baseline

| Task ID | Title | Owner | Status | Phase | Architecture area | Real compute? | Required ledgers | Notes |
|---|---|---|---|---|---|---|---|---|
| TASK-0000 | Initialize Codex workspace skeleton | assistant | completed | P0 | repo-governance | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE | Generated initial architecture workspace. |
| TASK-0005 | Add architecture foundation contracts and guardrails | assistant | completed | P0 | core-contracts, repo-governance | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, ADR_INDEX, DUPLICATION_LEDGER | Establishes core models and verifier checks before deep engine implementation. |
| TASK-0006 | Add scientific evidence and repair governance contracts | assistant | completed | P0 | core-contracts, science-governance, repo-governance | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, ADR_INDEX, DECISION_LOG, RISK_REGISTER, DUPLICATION_LEDGER | Closes evidence level, claim release, reference state, and self-repair governance before real implementation. |
| TASK-0007 | Clarify best-option reuse policy for legacy and external sources | assistant | completed | P0 | repo-governance, legacy-reuse, oss-reuse | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, DECISION_LOG, RISK_REGISTER, LEGACY_REUSE_LEDGER | Ensures old project tools/configurations are candidate inputs, not automatic winners. |
| TASK-0008 | Add provider, secret, and source registry foundation | assistant | completed | P0 | core-contracts, source-governance, security | no | TASK_LOG, PR_LEDGER, TEST_EVIDENCE, OSS_REUSE_LEDGER, COMPONENT_REGISTRY, INTERFACE_REGISTRY, ADR_INDEX, DECISION_LOG, RISK_REGISTER, SOURCE_REGISTRY | Establishes provider metadata and secret reference contracts before provider adapter implementation. |

## Required Reading Packs

### TASK-0009 Add execution routing and implementation task registry model

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/00_PROJECT_CHARTER.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/execution/README.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/templates/CODEX_TASK.md`
- `docs/templates/CODEX_PR_REPORT.md`

Completion standard:

- `ARCHITECTURE_MAP.md` is a routing entry point with task routes and ownership boundaries.
- `TASK_REGISTRY.md` contains phase sequencing, task status model, active queue, completed baseline, and required reading packs.
- `03_CODEX_EXECUTION_PROTOCOL.md`, `AGENTS.md`, prompts, and templates point to route-based reading instead of fixed full-context reading.
- Repository verifier checks the presence of the routing model and active task registry sections.

Verification:

- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q`
- `uv run pre-commit run --all-files`

Risk gate:

- This task must not implement provider adapters, scientific parsers, engine plugins, storage adapters, runners, or real compute.

### TASK-0010 Inventory old project provider/source configuration as redacted candidates

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/17_SECURITY_AND_SECRETS.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`

Completion standard:

- Legacy provider/source configuration is inventoried by capability, endpoint type, auth scheme, and secret reference name only.
- No real secret values, account names, hostnames requiring confidentiality, or tokens are copied.
- Candidate sources are compared against official APIs/SDKs and maintained OSS before selection.

Verification:

- `uv run python tools/verify_repo_contracts.py`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop immediately if a file contains real secret values; record only redacted metadata and never paste the value into docs or chat.

### TASK-0011 Implement first source provider dry-run adapter

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/17_SECURITY_AND_SECRETS.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/adr/ADR-0013-provider-secret-source-registry.md`
- relevant package `AGENTS.md`

Completion standard:

- One provider adapter runs in dry-run or fixture mode without secret values.
- Adapter emits source/provider metadata and non-claim evidence.
- Source selection rationale is recorded.

Verification:

- Provider adapter unit tests.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`

Risk gate:

- Dry-run, fixture, or provider metadata output cannot be represented as an accepted scientific result.

### TASK-0012 Add artifact and provenance dry-run vertical slice

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- A core dry-run artifact/provenance/evidence packet connects artifact receipts, provenance events, and evidence records end to end.
- The implementation reuses existing `ArtifactReceipt`, `ArtifactBundle`, `ProvenanceEvent`, `EvidenceRecord`, and `DomainRef` contracts.
- Dry-run evidence remains limited to engineering validation and cannot support accepted or externally released scientific claims.
- No artifact store implementation, CAS implementation, provenance event bus, queue, database write, object-store write, runner, CLI, or real compute path is added.

Verification:

- Core artifact/provenance dry-run unit tests.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the change requires a second CAS, artifact store, event model, validator system, approval system, runner, queue, CLI, or real infrastructure side effect.

### TASK-0013 Add first parser fixture replay contract

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- relevant engine package `AGENTS.md`

Completion standard:

- One engine package exposes a fixture replay parser contract using existing core artifact, parsed result, gate, provenance, and evidence contracts.
- The parser replay uses a small license-safe fixture and performs no real compute, SSH, SLURM, network, database, object-store, queue, or runner work.
- Parser replay evidence is recorded as `PARSER_REPLAY` with claim eligibility no higher than engineering validation.
- Legacy and OSS parser alternatives are compared and recorded before selecting the implementation path.

Verification:

- Engine package parser replay unit tests.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if parser replay requires real compute, hidden scientific defaults, production imports from legacy/tools/tests/examples, duplicated artifact/provenance/gate systems, or accepted/external scientific claim eligibility.

### TASK-0014 Add first engine plugin skeleton without real compute

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- relevant engine package `AGENTS.md`

Completion standard:

- One engine package exposes a no-real-compute plugin skeleton through the existing core `CalculationEngine` and `PluginRegistry` contracts.
- The plugin declares an explicit VASP method profile, validates VASP task/profile compatibility through `GateResult`, and materializes a dry-run input bundle without writing files or invoking VASP.
- Submission remains delegated to the core `Runner` port and no SSH, SLURM, VASP executable, database, object-store, queue, artifact store, CLI, or real compute path is added.
- Current Chem Compute abstractions, official/open-source options, legacy candidates, and the selected implementation path are compared and recorded.

Verification:

- Engine package plugin skeleton unit tests.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the skeleton requires real compute, hidden scientific defaults, production imports from legacy/tools/tests/examples, duplicated plugin/artifact/provenance/gate/runner systems, or accepted/external scientific claim eligibility.

### TASK-0015 Add authorized no-op runner and compute ledger flow

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/16_OBSERVABILITY_AND_OPERATIONS.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPUTE_RUN_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/RISK_REGISTER.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- relevant core and ops package `AGENTS.md`
- `docs/adr/ADR-0007-real-compute-allowed-with-authorization.md`

Completion standard:

- Core exposes a local no-op `Runner` implementation or helper flow that validates `ComputeAuthorization`, runner profile, plugin ID, command preview, and resource budget through `GateResult` before producing any run handle.
- The no-op flow returns auditable run receipt data: `RunHandle`, observations, log artifact receipt metadata, provenance events, and a compute-run registry entry without executing external commands or writing to infrastructure.
- Example authorization and `COMPUTE_RUN_REGISTRY.md` show how the no-op receipt is logged while clearly marking that no external compute or scientific result was produced.
- Current Chem Compute contracts, maintained OSS/workflow options, and legacy runner infrastructure are compared and recorded; legacy runner/SSH/SLURM frameworks are not reused.

Verification:

- Core no-op runner unit tests.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the implementation requires SSH, SLURM, VASP, Gaussian, MD, ML training, database/object-store writes, queue consumers, secrets, non-local process execution, duplicated runner/artifact/provenance/approval systems, or any accepted/external scientific claim eligibility.

### TASK-0016 Add campaign dry-run orchestration and draft claim evidence binding

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- relevant campaign and knowledge package `AGENTS.md`

Completion standard:

- `chem_compute_campaign` exposes a dry-run orchestration API that builds an inspectable `WorkflowGraph`, resolves an engine through core `PluginRegistry`, validates and renders inputs through the engine contract, and submits only through the local no-op runner flow.
- The campaign receipt links hypothesis, task, run, evidence, and a draft `Claim` using existing core contracts; evidence remains `DRY_RUN` with claim eligibility no higher than engineering validation.
- No campaign code imports legacy packages, raw engine implementation details, scripts, tools, examples, databases, object stores, queues, or knowledge-store implementations.
- OSS/workflow options and legacy campaign/runner alternatives are compared and recorded before selecting the implementation path.

Verification:

- Campaign dry-run orchestration unit tests.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, network provider calls, database/object-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated workflow engines, duplicated knowledge stores, or direct engine-specific command construction in campaign.

### TASK-0017 Add knowledge dry-run claim evidence projection

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `packages/chem_compute_knowledge/AGENTS.md`

Completion standard:

- `chem_compute_knowledge` exposes a dry-run projection API that creates an inspectable in-memory claim/evidence graph from a hypothesis reference, an `EvidenceRecord`, and a draft `Claim`.
- The projection reuses existing core `DomainRef`, `EvidenceRecord`, `Claim`, `ClaimReleasePolicy`, and `GateResult` contracts, and returns an explicit claim-support gate.
- Dry-run, fixture, parser-replay, remote-receipt, model-prediction, and background-only evidence cannot promote claims beyond draft or engineering validation in this projection.
- No knowledge code imports campaign, engine packages, legacy packages, scripts, tools, examples, databases, object stores, vector stores, queues, or artifact stores.
- OSS knowledge graph options and legacy hypothesis/claim graph alternatives are compared and recorded before selecting the implementation path.

Verification:

- Knowledge dry-run projection unit tests.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, network provider calls, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated knowledge stores, duplicated provenance/evidence systems, or imports from campaign/engine/legacy packages.

### TASK-0018 Add CLI campaign dry-run vertical slice

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- relevant engine package `AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` emits machine-readable JSON for an end-to-end dry-run receipt that links a Crossref request preview, campaign workflow, local no-op run receipt, dry-run evidence, draft claim, and in-memory knowledge projection.
- CLI code remains thin: it parses user-facing arguments, calls a campaign-owned application helper, serializes output, and does not import engine packages, legacy packages, scripts, tools, examples, databases, object stores, queues, or knowledge-store implementations.
- The campaign helper uses existing core `PluginRegistry`, `NoOpRunner`, `ComputeAuthorization`, `CalculationTask`, evidence, claim, and gate contracts; engine registration happens through approved plugin interfaces.
- The command performs no real compute, SSH, SLURM, network provider calls, database/object-store/vector-store writes, queue consumers, or accepted/external scientific claim promotion.
- OSS and legacy CLI/orchestration alternatives are compared and recorded before completion.

Verification:

- CLI dry-run command unit tests with JSON assertions.
- Campaign helper unit tests as needed.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, live literature provider calls, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, a duplicated CLI framework, duplicated workflow engine, duplicated knowledge store, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0019 Add CLI campaign plan JSON-spec dry-run

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- relevant engine package `AGENTS.md`

Completion standard:

- `chem-compute campaign plan --spec <json>` emits machine-readable JSON for an inspectable dry-run plan built from a user-provided spec.
- The plan includes campaign ID, hypothesis reference, requested literature query metadata, engine ID, method profile ID, task ID, workflow node/edge summary, evidence ceiling, and explicit safety flags.
- Campaign code owns spec validation and workflow planning; CLI code only reads JSON, delegates to the campaign helper, and serializes output.
- The command does not run literature providers, plugin renderers, runners, real compute, SSH, SLURM, databases, object stores, vector stores, queues, or claim release.
- Current Chem Compute contracts, OSS workflow/spec alternatives, and legacy CLI/campaign alternatives are compared and recorded.

Verification:

- Campaign plan helper unit tests with JSON-spec assertions.
- CLI `campaign plan --spec` unit tests with JSON output assertions.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, live provider calls, runner submission, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated workflow/spec engines, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0020 Add CLI campaign plan spec-file dry-run

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`

Completion standard:

- `chem-compute campaign plan --spec-file <path>` emits the same machine-readable plan schema as `--spec <json>`.
- CLI code reads a local JSON object file, delegates validation/planning to `chem_compute_campaign.build_campaign_plan_cli_payload`, and reports invalid JSON or non-object specs as CLI parameter errors.
- A small checked-in example campaign plan spec is available for manual smoke use and does not contain secrets, hosts, accounts, paths, or scientific result claims.
- The command performs no literature provider calls, plugin renderer calls, runner submission, real compute, SSH, SLURM, databases, object stores, vector stores, queues, or claim release.
- Current Chem Compute contracts, OSS CLI/file parsing alternatives, and legacy file-based campaign CLI alternatives are compared and recorded.

Verification:

- CLI `campaign plan --spec-file` unit tests with JSON output assertions.
- Example spec JSON parse/smoke test.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, live provider calls, runner submission, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated workflow/spec engines, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0021 Add CLI campaign dry-run spec-file receipt

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`
- relevant engine package `AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run --spec-file <path>` emits machine-readable JSON for an end-to-end dry-run receipt derived from the same local campaign plan spec shape used by `campaign plan --spec-file`.
- Campaign code owns spec validation and dry-run receipt construction; CLI code only reads JSON, parses user-facing options, delegates to the campaign helper, and serializes output.
- The receipt links campaign ID, hypothesis, literature request preview, local no-op run receipt, dry-run evidence, draft claim, and in-memory knowledge projection with explicit safety flags.
- The command performs no live literature provider calls, plugin capability probing beyond approved dry-run registration, real compute, SSH, SLURM, database/object-store/vector-store writes, queue consumers, persistent campaign state, or accepted/external claim release.
- Current Chem Compute contracts, OSS CLI/file parsing/workflow alternatives, and legacy file-backed dry-run/manifest alternatives are compared and recorded.

Verification:

- Campaign spec-file dry-run helper unit tests with JSON assertions.
- CLI `campaign dry-run --spec-file` unit tests with JSON output assertions.
- Example spec smoke test.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, live provider calls, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, a duplicated workflow/spec engine, a duplicated knowledge store, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0022 Add CLI campaign spec validation dry-run

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`

Completion standard:

- `chem-compute validate campaign-spec --spec-file <path>` emits machine-readable JSON confirming whether a local campaign spec matches the existing campaign plan spec shape.
- Campaign code owns spec validation and returns campaign ID, hypothesis ID, literature provider ID, engine ID, task ID, evidence ceiling, validation status, and explicit safety flags.
- CLI code only reads a local JSON object file, delegates validation to campaign, serializes successful output, and reports invalid JSON or non-object specs as CLI parameter errors.
- The command performs no literature provider calls, plugin renderer calls, runner submission, real compute, SSH, SLURM, database/object-store/vector-store writes, queue consumers, persistent campaign state, or claim release.
- Current Chem Compute contracts, OSS schema validation alternatives, and legacy spec/manifest validation alternatives are compared and recorded.

Verification:

- Campaign spec validation helper unit tests with JSON assertions.
- CLI `validate campaign-spec --spec-file` unit tests with JSON output assertions.
- Example spec validation smoke test.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, live provider calls, plugin renderer calls, runner submission, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, a duplicated schema/workflow engine, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0062 Add VASP MCP task-readiness audit checklist

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/servers/vasp.py`
- `packages/chem_compute_core/tests/test_project_mcp_servers.py`
- `C:\Users\yangz\.codex\attachments\30be648c-0f82-4084-9c6a-9be9c28414d7\pasted-text-1.txt`

Completion standard:

- `chem-vasp` exposes `vasp_rule_catalog` for the 26-section checklist and `vasp_task_readiness_audit` for task-directory auditing.
- Audit output uses the required risk levels and each finding carries `check_id`, `evidence_file`, `actual_value`, `expected_rule`, and `impact`.
- Static acceptance requires parseable `TOTEN` but does not require relax-only `reached required accuracy`.
- `vasp_acceptance_by_family` includes the readiness audit and rejects when audit status is `BLOCK` or `FAIL`.
- Specialized structure, defect, electronic postprocess, remote cluster, VASPKIT/VTST, MD, and knowledge follow-up work is surfaced as owner MCP recommendations instead of duplicating those MCP responsibilities inside VASP audit.
- No new Python dependency or real compute is introduced.

Verification:

- `uv run ruff check tools/mcp/servers/vasp.py tools/mcp/servers/vasp_audit.py tools/mcp/servers/vasp_audit_utils.py packages/chem_compute_core/tests/test_project_mcp_servers.py`
- `uv run pytest packages/chem_compute_core/tests/test_project_mcp_servers.py -q -k "vasp_task_readiness_audit or vasp_required_task_family_tools_run_on_fixture"`
- `uv run pytest packages/chem_compute_core/tests/test_project_mcp_servers.py -q`
- `uv run python -m compileall tools/mcp`
- `uv run python tools/verify_repo_contracts.py`
- `uv run pre-commit run --all-files`
- local Codex MCP installer rerun and installed `chem-vasp` `initialize`/`tools/list`/`vasp_rule_catalog` smoke.

Risk gate:

- This developer-tooling audit is not product StateCenter truth, not compute authorization, not artifact promotion, not capability promotion, and not final scientific acceptance. Deep structure/electronic/defect/remote checks remain owned by their specialized MCPs and future product validators.

### TASK-0063 Add VASP MCP compute-task audit aggregator

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/servers/vasp.py`
- `tools/mcp/servers/vasp_audit.py`
- `tools/mcp/servers/vasp_audit_utils.py`
- `packages/chem_compute_core/tests/test_project_mcp_servers.py`

Completion standard:

- `chem-vasp` exposes `vasp_compute_task_audit`, `vasp_task_dependency_dag_check`, `vasp_cost_queue_strategy`, and `vasp_canonical_directory_check`.
- `vasp_compute_task_audit` returns one JSON report combining structure, VASP, remote, postprocess, provenance, dependency-DAG, cost/queue, and canonical-directory sections.
- `vasp_compute_task_audit` supports `backend=remote`, `target`, bounded remote white-list snapshots, and declared parent/dependency snapshot reuse before running the same local audit chain.
- DAG checks block static tasks without an accepted relax/slab/adsorption parent and block postprocess/electronic tasks without an accepted static parent.
- Cost/queue strategy estimates atom count, KPOINTS count, family multiplier, resource assumption, cost score, priority class, and manual budget review flag without submitting jobs.
- Canonical directory checks detect non-canonical names and duplicate logical-task branches under the provided campaign root.
- No dependency, job submission, VASP run, remote mutation, product state write, artifact promotion, or capability promotion is introduced.

Verification:

- `uv run pytest packages/chem_compute_core/tests/test_project_mcp_servers.py -q -k "dependency_dag or cost_queue_strategy or canonical_directory or compute_task_audit"`
- `uv run pytest packages/chem_compute_core/tests/test_project_mcp_servers.py -q -k "vasp_compute_task_audit_supports_remote_backend_snapshot or vasp_remote_snapshot_decoder_creates_destination_dir"`
- `uv run pytest packages/chem_compute_core/tests/test_project_mcp_servers.py -q`
- `uv run ruff check tools/mcp/servers/vasp.py packages/chem_compute_core/tests/test_project_mcp_servers.py`
- `uv run ruff check tools/mcp packages/chem_compute_core/tests/test_project_mcp_servers.py`
- `uv run python -m compileall tools/mcp`
- `uv run python tools/verify_repo_contracts.py`
- local Codex MCP installer rerun and installed `chem-vasp` `initialize`/`tools/list`/`vasp_compute_task_audit` smoke.
- `uv run pre-commit run --all-files`

Risk gate:

- This MCP aggregation is a developer audit report only. It must not become the product StateCenter, runner, queue strategy authority, artifact/provenance store, accepted VASP result, remote file mutator, or final scientific conclusion.

### TASK-C2-001 Implement ResearchQuestion intake gate

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\01_总系统\07_科研决策核心对象字段字典.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\10_科研调研_方案生成_方法参数决策层.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02_PYDANTIC_MODEL_MANIFEST.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\IMPLEMENTATION_QUEUE.yaml`

Completion standard:

- `ResearchQuestion` runtime/Pydantic model and `build_research_question_from_mission` exist under campaign ownership.
- User goal fixtures cover adsorption, diffusion, thermochemistry, defect stability, ML screening, and ambiguity.
- Ambiguous tasks produce clarification/blocked output and cannot compile a TaskGraph.
- No VASP/Gaussian/MD/ML final input, runner handle, or accepted claim is produced.

Verification:

- `uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`
- `uv run python tools/verify_repo_contracts.py`

Risk gate:

- Stop if implementation maps raw user text directly to executable TaskGraph, engine task, final input, remote command, or claim.

### TASK-C2-002 Implement ResearchContextPackage source/tool evidence gate

- Required reading from TASK-C2-001.
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\11_任务驱动调研检索完整任务链.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\06_治理与参考\18_本机远端工具能力底图_2026-06-22.md`

Completion standard:

- `ResearchContextPackage` separates background evidence, method evidence, parameter evidence, conflicting evidence, legacy refs, and tool availability refs.
- Review/editorial/news/background-only sources cannot support parameter decisions.
- Missing method/parameter evidence produces an explicit gap or blocked decision, not silent defaults.
- Tool audit and MCP/tool smoke can establish availability only, not route or parameter correctness.

Verification:

- `uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`
- `uv run python tools/verify_repo_contracts.py`

Risk gate:

- Stop if literature metadata, tool availability, old project template, or model prediction is treated as final parameter authority.

### TASK-C2-003 Implement CandidateWorkflowSet generation

- Required reading from TASK-C2-001.
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\11_候选科研路线生成_评分_选择规则.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\00_VASP子程序总设计.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\Gaussian子程序\00_Gaussian子程序总设计.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\MD子程序\00_MD子程序总设计.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\ML子程序\00_ML子程序总设计.md`

Completion standard:

- `generate_candidate_workflows` emits multiple candidate routes with modeling assumptions, method candidates, parameter candidates, required capabilities, required authorizations, expected artifacts, expected evidence level, and rejection/selection rationale placeholders.
- Adsorption, diffusion, and thermochemistry fixtures each produce at least three plausible routes.
- Single fixed-template output is rejected unless `manual_reproduction_mode` is explicit.

Verification:

- `uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`
- `uv run python tools/verify_repo_contracts.py`

Risk gate:

- Stop if a domain-specific template becomes the only route for normal automatic research tasks.

### TASK-C2-004 Implement WorkflowScoreMatrix and selected/rejected route rationale

- Required reading from TASK-C2-003.

Completion standard:

- `score_candidate_workflows` covers scientific_fit, evidence_strength, compute_cost, setup_risk, execution_risk, recovery_ease, available_capability, source_support, and user_constraint_fit.
- `select_candidate_workflow` returns selected and rejected rationale.
- High-cost or scientific-scope-conflicting routes set `human_review_required` instead of auto-executing.

Verification:

- `uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`
- `uv run python tools/verify_repo_contracts.py`

Risk gate:

- Stop if score or rank is treated as scientific conclusion, approval, or execution success.

### TASK-C2-005 Implement MethodDecision ModelingDecision ParameterDecisionSet

- Required reading from TASK-C2-004.
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- Domain design docs for the affected VASP/Gaussian/MD/ML path.

Completion standard:

- `select_method_and_parameters` returns method, modeling, and parameter decisions with source refs for every execution-relevant parameter.
- Missing source refs block real execution and final input compilation.
- ML prediction can only propose downstream validation nodes, never replace VASP/Gaussian/MD validation.
- Mature libraries and official tools are used or adapter-planned for commodity parameter/input semantics before from-scratch logic.

Verification:

- `uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`
- `uv run python tools/verify_repo_contracts.py`

Risk gate:

- Stop if defaults are silently accepted without source/rule/manual provenance, or if domain code starts owning route/parameter decisions.

### TASK-C2-006 Compile ResearchDecisionPackage to CampaignSpec and TaskGraph

- Required reading from TASK-C2-005.
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`

Completion standard:

- `ResearchDecisionPackage` is required before compiling executable TaskGraph nodes.
- `compile_campaign_spec_from_research_decision` and `compile_task_graph_from_research_decision` attach research, method, modeling, parameter, approval, preflight, artifact/evidence, and qualification refs to domain nodes.
- Tests prove Mission/direct template to executable TaskGraph fails.
- Domain final input compile tasks cannot consume only raw Mission, CLI spec, web form, MCP output, or fixed template.

Verification:

- `uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`
- `uv run python tools/verify_repo_contracts.py`

Risk gate:

- Stop if TaskGraph compilation can bypass `ResearchDecisionPackage`, or if compiled nodes imply real compute, accepted claim, or capability promotion.

### TASK-CORE-001 Implement authoritative state model seeds

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/01_TARGET_ARCHITECTURE.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/09_DATA_PLATFORM_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-CORE-001.md`
- `packages/chem_compute_core/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\09_CODEX_SLICE_PROMPTS\PROMPT-SLICE-CORE-001.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-CORE-001-authoritative-state-models.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\05_LEGACY_CODE_ANCHOR_MAP.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\06_OSS_REFERENCE_MANIFEST.yaml`

Completion standard:

- `chem_compute_core.models_state` exposes `MissionModel`, `CampaignModel`, `TaskGraphModel`, and `TaskNodeModel` plus pure builders `build_mission_model_from_request`, `build_campaign_seed`, `build_task_graph_seed`, and `build_task_node`.
- The checked-in fixture `fixtures/core/mission_campaign_taskgraph_minimal.json` constructs all four models with enum-bound state fields, refs, and a qualification ceiling no higher than engineering/dry-run fixture scope.
- Tests assert unknown state enum values are rejected, negative replan counts are rejected, and forbidden output fields such as runner handles, remote submit receipts, accepted claims, scientific conclusions, capability promotion, and final success are absent.
- No network call, real compute, filesystem write, ledger mutation, artifact/provenance store, PostgreSQL/MinIO/Qdrant/NATS/Redis integration, runner submission, claim release, state-center service, or capability promotion is added.
- Current Chem Compute Pydantic contracts, AiiDA provenance/process concepts, and legacy state-transition anchors are compared and recorded.

Verification:

- `uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q`
- `uv run pytest packages/chem_compute_core -q`
- `uv run ruff check packages/chem_compute_core/src/chem_compute_core/models_state.py packages/chem_compute_core/src/chem_compute_core/__init__.py packages/chem_compute_core/tests/test_authoritative_state_models.py`
- `uv run python tools/verify_repo_contracts.py`
- `uv run --all-packages pytest -q`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice needs a database-backed state store, event stream, TaskCenter service, execution state machine, authorization ticket, runner handle, artifact/provenance store, claim release, accepted/external scientific claim, capability promotion, engine-specific fields, production legacy imports, or new workflow/orchestration dependency.

### TASK-CORE-002 Implement authorization ticket model seeds

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/01_TARGET_ARCHITECTURE.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/09_DATA_PLATFORM_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-CORE-002.md`
- `packages/chem_compute_core/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\09_CODEX_SLICE_PROMPTS\PROMPT-SLICE-CORE-002.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-CORE-002-authorization-ticket.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\01_CANONICAL_ENUMS.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\03_执行与数据\06_授权票据_审批记录_副作用字段规范.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\05_LEGACY_CODE_ANCHOR_MAP.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\06_OSS_REFERENCE_MANIFEST.yaml`

Completion standard:

- `chem_compute_core.authorization` exposes `ApprovalRequestModel`, `ApprovalDecisionModel`, `AuthorizationTicketModel`, `ApprovalRequestCreate`, `ApprovalDecisionCreate`, `AuthorizationTicketIssueRequest`, `ApprovalState`, `SideEffectLevel`, `build_approval_request`, `record_approval_decision`, `issue_authorization_ticket_from_decision`, and `validate_side_effect_level`.
- The checked-in fixture `fixtures/core/authorization_ticket_minimal.json` constructs a request -> decision -> ticket object chain with `side_effect_level`, scoped refs, granted scope, allowed actions, resource limits, target environment, and stop conditions.
- Tests assert unknown side-effect/approval enum values are rejected, `granted_scope = all` is rejected, P4+ tickets without `allowed_commands` are rejected, missing expiration is rejected, and forbidden output fields such as runner handles, remote submit receipts, accepted claims, scientific conclusions, capability promotion, and final success are absent.
- No network call, real compute, filesystem write, ledger mutation, artifact/provenance store, PostgreSQL/MinIO/Qdrant/NATS/Redis integration, runner submission, claim release, state-center service, or capability promotion is added.
- Current Chem Compute Pydantic contracts, legacy execution authorization/side-effect anchors, and no-direct-OSS-dependency decision are compared and recorded.

Verification:

- `uv run pytest packages/chem_compute_core/tests/test_authorization_ticket.py -q`
- `uv run pytest packages/chem_compute_core -q`
- `uv run ruff check packages/chem_compute_core/src/chem_compute_core/authorization.py packages/chem_compute_core/src/chem_compute_core/__init__.py packages/chem_compute_core/tests/test_authorization_ticket.py`
- `uv run python tools/verify_repo_contracts.py`
- `uv run --all-packages pytest -q`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice needs a database-backed authorization store, event stream, TaskCenter service, execution state machine, runner handle, remote submit receipt, artifact/provenance store, claim release, accepted/external scientific claim, capability promotion, engine-specific fields, production legacy imports, or new workflow/orchestration dependency.

### TASK-CORE-003 Implement artifact provenance receipt model seeds

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/01_TARGET_ARCHITECTURE.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-CORE-003.md`
- `packages/chem_compute_core/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\09_CODEX_SLICE_PROMPTS\PROMPT-SLICE-CORE-003.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-CORE-003-artifact-provenance-receipt.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\05_LEGACY_CODE_ANCHOR_MAP.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\06_OSS_REFERENCE_MANIFEST.yaml`

Completion standard:

- `chem_compute_core.artifact_provenance` exposes `ArtifactReceiptCreate`, `ArtifactReceiptModel`, and `build_artifact_receipt`.
- `chem_compute_core.provenance_events` exposes `ProvenanceEventCreate`, `ProvenanceEventModel`, and `build_provenance_event`.
- The checked-in fixture `fixtures/core/artifact_provenance_minimal.json` constructs receipt and event objects with artifact receipt ID, URI, SHA-256 integrity metadata, artifact role, producer ref, provenance event ID, subject/input/output refs, actor, timestamp, and evidence-level ceiling.
- Tests assert unknown evidence level values are rejected, invalid SHA-256 metadata is rejected, provenance events must have at least one output ref, accepted/final evidence ceilings are rejected, and forbidden output fields such as runner handles, remote submit receipts, accepted claims, scientific conclusions, capability promotion, and final success are absent.
- No network call, real compute, filesystem write outside fixtures, artifact-store write, provenance-store write, database/object-store/vector-store integration, runner submission, claim release, state-center service, or capability promotion is added.
- Current Chem Compute artifact/provenance contracts, AiiDA/W3C PROV semantic references, and legacy remote-action/task-runtime anchors are compared and recorded.

Verification:

- `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q`
- `uv run pytest packages/chem_compute_core -q`
- `uv run ruff check packages/chem_compute_core/src/chem_compute_core/artifact_provenance.py packages/chem_compute_core/src/chem_compute_core/provenance_events.py packages/chem_compute_core/src/chem_compute_core/__init__.py packages/chem_compute_core/tests/test_artifact_provenance_receipt.py`
- `uv run python tools/verify_repo_contracts.py`
- `uv run --all-packages pytest -q`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice needs a database-backed artifact/provenance store, content addressing/CAS implementation, event bus, TaskCenter service, execution state machine, runner handle, remote submit receipt, accepted/external scientific claim, capability promotion, engine-specific parser/rendering logic, production legacy imports, or new workflow/orchestration dependency.

### TASK-CORE-004 Implement local state transition and explanation seeds

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-CORE-004.md`
- `packages/chem_compute_core/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\02_任务中枢层.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\04_状态体系与状态解释体系.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\03_执行与数据\10_事件总线_队列主题_重放策略.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\06_治理与参考\05_旧实现锚点到新设计文档对照表.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-CORE-001-authoritative-state-models.md`

Completion standard:

- `chem_compute_core.state_center` exposes `StateTransitionRequest`, `StateTransitionRecordModel`, `StateExplanationModel`, `ParticipantStatus`, `record_state_transition`, and `build_state_explanation`.
- The checked-in fixture `fixtures/core/state_transition_minimal.json` constructs a local state transition for a ResearchDecisionPackage-gated TaskGraph node with authoritative object ref, state family, previous/current state, actor, blockers, warnings, next actions, evidence refs, qualification ceiling, and participant statuses.
- Tests assert blocked transitions require next actions, user-facing explanations preserve authoritative refs and qualification ceilings, invalid participant statuses are rejected, final-success style states are rejected for this fixture-local slice, and forbidden output fields such as runner handles, remote submit receipts, final domain inputs, accepted claims, scientific conclusions, capability promotion, and final success are absent.
- Core owns state DTOs and explanation construction; no persistent state center service, event bus, queue consumer, TaskCenter service, runner submission, final input rendering, artifact/provenance store write, claim release, accepted/external scientific claim, or capability promotion is added.
- Current Chem Compute state models, official/OSS state/provenance/workflow references, and legacy task-runtime state anchors are compared and recorded.

Verification:

- `uv run pytest packages/chem_compute_core/tests/test_state_center.py -q`
- `uv run pytest packages/chem_compute_core -q`
- `uv run ruff check packages/chem_compute_core/src/chem_compute_core/state_center.py packages/chem_compute_core/src/chem_compute_core/__init__.py packages/chem_compute_core/tests/test_state_center.py`
- `uv run python tools/verify_repo_contracts.py`
- `uv run --all-packages pytest -q`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice needs persistent state storage, projection service, event bus, queue consumer, TaskCenter service, runner handle, remote submit receipt, command execution, final domain input rendering, artifact/provenance store write, database/object-store/vector-store integration, claim release, accepted/external scientific claim, capability promotion, production legacy imports, direct engine imports, or a workflow/orchestration dependency.

### TASK-KNOW-001 Implement evidence and claim basics model seeds

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-KNOW-001.md`
- `packages/chem_compute_knowledge/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\00_SPEC_INDEX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\03_CAPABILITY_REGISTRY_INITIAL.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\09_CODEX_SLICE_PROMPTS\PROMPT-SLICE-KNOW-001.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-KNOW-001-evidence-and-claim-basics.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\05_LEGACY_CODE_ANCHOR_MAP.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\06_OSS_REFERENCE_MANIFEST.yaml`

Completion standard:

- `chem_compute_knowledge.evidence_service` exposes `EvidenceRecordCreate`, `EvidenceRecordModel`, and `build_evidence_record`.
- `chem_compute_knowledge.claim_service` exposes `ClaimDraftRequest`, `ClaimModel`, and `build_draft_claim`.
- The checked-in fixture `fixtures/knowledge/evidence_claim_minimal.json` constructs draft evidence and claim objects with evidence level, source ref, content summary, artifact/provenance refs, quality flags, claim eligibility, evidence record refs, qualification ceiling, and no release state.
- Tests assert unknown enum values are rejected, evidence claim eligibility cannot exceed the evidence-level ceiling, draft claims must include evidence refs, draft claim qualification ceilings cannot exceed proposal/internal review support, and forbidden output fields such as runner handles, remote submit receipts, accepted claims, scientific conclusions, capability promotion, and final success are absent.
- No network call, real compute, filesystem write outside fixtures, knowledge store, evidence ledger, claim store, review workflow, claim release, database/object-store/vector-store integration, runner submission, or capability promotion is added.
- Current Chem Compute core governance contracts, the `SLICE-KNOW-001` no-OSS dependency decision, and legacy evidence-path behavior anchor are compared and recorded.

Verification:

- `uv run pytest packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q`
- `uv run pytest packages/chem_compute_knowledge -q`
- `uv run ruff check packages/chem_compute_knowledge/src/chem_compute_knowledge/evidence_service.py packages/chem_compute_knowledge/src/chem_compute_knowledge/claim_service.py packages/chem_compute_knowledge/src/chem_compute_knowledge/__init__.py packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py`
- `uv run python tools/verify_repo_contracts.py`
- `uv run --all-packages pytest -q`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice needs a database-backed knowledge store, evidence ledger, claim store, claim-review workflow, claim release, policy engine, artifact/provenance store, event bus, TaskCenter service, runner handle, remote submit receipt, accepted/external scientific claim, capability promotion, production legacy imports, or new knowledge graph/provenance dependency.

### TASK-OPS-001 Implement repair admission and reentry model seeds

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-OPS-001.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_ops/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\00_SPEC_INDEX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\03_CAPABILITY_REGISTRY_INITIAL.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\09_CODEX_SLICE_PROMPTS\PROMPT-SLICE-OPS-001.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-OPS-001-repair-admission-and-reentry.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\05_LEGACY_CODE_ANCHOR_MAP.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\06_OSS_REFERENCE_MANIFEST.yaml`

Completion standard:

- `chem_compute_core.repair_contracts` exposes `RepairAdmissionRequest`, `RepairAttemptRecordRequest`, `ReentryDecisionRequest`, `RepairAdmissionRecordModel`, `RepairAttemptModel`, `ReentryDecisionModel`, and `RepairState`.
- `chem_compute_ops.repair_ops` exposes pure P0 builders `admit_repair_branch`, `record_repair_attempt`, and `record_reentry_decision` with no file write, network call, ledger mutation, runner submission, artifact creation, claim release, or capability promotion.
- The checked-in fixture `fixtures/ops/repair_admission_minimal.json` constructs repair admission, repair attempt, approved reentry, and rejected reentry objects with source failure refs, sandbox refs, admitted/forbidden scope, optional authorization and patch artifact refs, validation command preview, limitations, explicit decision reason, target refs, and monitoring refs.
- Tests assert unknown repair states are rejected, admission scope is bounded and does not overlap forbidden scope, qualification ceilings cannot exceed the fixture/local boundary, approved reentry requires explicit target refs, and forbidden output fields such as runner handles, remote submit receipts, accepted claims, scientific conclusions, capability promotion, and final success are absent.
- No sandbox runtime, direct mainline patching, subprocess execution, remote scheduler submit, network call, real compute, persistent state store, repair ledger, artifact/provenance store write, claim release, accepted/external scientific claim, capability promotion, or final success is added.
- Current Chem Compute core state/authorization seeds, the legacy repo-patch and sandbox behavior anchors, and the custodian semantic-reference-only OSS option are compared and recorded.

Verification:

- `uv run pytest packages/chem_compute_ops/tests/test_repair_admission.py -q`
- `uv run pytest packages/chem_compute_ops -q`
- `uv run pytest packages/chem_compute_core -q`
- `uv run ruff check packages/chem_compute_core/src/chem_compute_core/repair_contracts.py packages/chem_compute_core/src/chem_compute_core/__init__.py packages/chem_compute_ops/src/chem_compute_ops/repair_ops.py packages/chem_compute_ops/src/chem_compute_ops/__init__.py packages/chem_compute_ops/tests/test_repair_admission.py`
- `uv run python tools/verify_repo_contracts.py`
- `uv run --all-packages pytest -q`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice needs a real sandbox runtime, direct file patching, subprocess execution, runner handle, remote submit receipt, TaskCenter service, persistent state store, repair ledger, artifact/provenance store write, database/object-store/vector-store integration, claim release, accepted/external scientific claim, capability promotion, production legacy imports, or a new repair/workflow/execution framework.

### TASK-OPS-002 Implement TaskCenter admission DTO gate

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-OPS-002.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_ops/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\IMPLEMENTATION_QUEUE.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02_PYDANTIC_MODEL_MANIFEST.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\02_任务中枢层.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\04_状态体系与状态解释体系.md`

Completion standard:

- `chem_compute_ops.task_center` exposes `TaskCenterAdmissionRequest`, `TaskCenterAdmissionRecordModel`, `TaskCenterAdmissionState`, and `admit_task_graph_to_task_center`.
- The checked-in fixture `fixtures/ops/task_center_admission_minimal.json` constructs a local TaskCenter admission request with ResearchDecisionPackage, CampaignSpec, TaskGraph, task-node, authorization-ticket, artifact-expectation, provenance-expectation, and evidence-expectation refs.
- Tests assert a ResearchDecisionPackage-gated CampaignSpec/TaskGraph can be admitted into fixture-local TaskCenter readiness, missing decision refs block admission, execution-ready/final-input-ready payloads are rejected, and forbidden output fields such as runner handles, remote submit receipts, final domain inputs, accepted claims, scientific conclusions, capability promotion, and final success are absent.
- `chem_compute_ops` remains the owner of local admission DTOs and does not create persistent TaskCenter state, a queue, runner submission, artifact/provenance store writes, final input rendering, claim release, or capability promotion.
- Current Chem Compute C2/core contracts, mature workflow/orchestration references, and legacy TaskCenter/state-runtime anchors are compared and recorded.

Verification:

- `uv run pytest packages/chem_compute_ops/tests/test_task_center_admission.py -q`
- `uv run pytest packages/chem_compute_ops -q`
- `uv run pytest packages/chem_compute_core -q`
- `uv run ruff check packages/chem_compute_ops/src/chem_compute_ops/task_center.py packages/chem_compute_ops/src/chem_compute_ops/__init__.py packages/chem_compute_ops/tests/test_task_center_admission.py packages/chem_compute_ops/tests/test_repair_admission.py`
- `uv run python tools/verify_repo_contracts.py`
- `uv run --all-packages pytest -q`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice needs persistent state storage, a TaskCenter service, event stream, queue consumer, runner handle, remote submit receipt, command execution, final domain input rendering, artifact/provenance store write, database/object-store/vector-store integration, claim release, accepted/external scientific claim, capability promotion, production legacy imports, direct engine imports, or a new workflow/orchestration dependency.

### TASK-OPS-003 Bridge TaskCenter admission to state explanation

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-OPS-003.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_ops/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\02_任务中枢层.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\04_状态体系与状态解释体系.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\07_正式状态机与状态转移规则.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\07_附录\01_状态族总表.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\07_附录\06_状态转移矩阵.md`

Completion standard:

- `chem_compute_ops.task_center` exposes `explain_task_center_admission_state`.
- The helper consumes an existing `TaskCenterAdmissionRecordModel`, constructs a core-owned `StateTransitionRequest`, and returns a core `StateExplanationModel` through `record_state_transition` and `build_state_explanation`.
- Admitted admission records explain the TaskGraph transition from `validated` to `ready_to_dispatch`; blocked records explain `validated` to `blocked` with blockers and next actions preserved.
- The explanation preserves authoritative TaskGraph refs, admission metadata, node readiness, evidence expectation refs, qualification ceiling, and TaskCenter participant status while preserving forbidden output absence.
- No persistent state center, TaskCenter service, projection service, event stream, queue consumer, runner handle, remote submit receipt, command execution, final domain input, artifact/provenance store write, claim release, accepted/external scientific claim, final success, or capability promotion is added.
- Current Chem Compute TaskCenter/state-center contracts, mature workflow/history references, and legacy state-runtime anchors are compared and recorded.

Verification:

- `uv run pytest packages/chem_compute_ops/tests/test_task_center_admission.py -q`
- `uv run pytest packages/chem_compute_ops -q`
- `uv run pytest packages/chem_compute_core -q`
- `uv run ruff check packages/chem_compute_ops/src/chem_compute_ops/task_center.py packages/chem_compute_ops/src/chem_compute_ops/__init__.py packages/chem_compute_ops/tests/test_task_center_admission.py`
- `uv run python tools/verify_repo_contracts.py`
- `uv run --all-packages pytest -q`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice needs persistent state storage, projection service, event bus, queue consumer, TaskCenter service, runner handle, remote submit receipt, command execution, final domain input rendering, artifact/provenance store write, database/object-store/vector-store integration, claim release, accepted/external scientific claim, capability promotion, production legacy imports, direct engine imports, or a new workflow/orchestration dependency.

### TASK-0058 Author end-state Research OS design documentation tree from current repo, legacy systems, and OSS references

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/00_PROJECT_CHARTER.md`
- `docs/01_TARGET_ARCHITECTURE.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/05_DOMAIN_MODEL.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/09_DATA_PLATFORM_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/16_OBSERVABILITY_AND_OPERATIONS.md`
- `docs/17_SECURITY_AND_SECRETS.md`
- `docs/18_CODE_STYLE_AND_DEPENDENCY_POLICY.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/20_CODEX_SUBAGENT_OPERATING_MODEL.md`
- `docs/21_REPO_BOOTSTRAP_CHECKLIST.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `packages/*/AGENTS.md`
- Current package/file structure under `packages/`
- Legacy authority docs under `D:\SYSTEM\Desktop\codex-main\chemistry_programs\docs\` plus the VASP/Gaussian/MD/ML authority documents and key execution/control implementation anchors

Completion standard:

- A desktop folder contains a complete Chinese end-state design-document tree for the new Research OS, not an MVP or roadmap.
- The tree includes at minimum: source inventory and reading order, key pitfalls and anti-patterns, total document tree map, top-level system skeleton, persistent brain layer, task-control layer, capability registration layer, execution layer, result/evidence/history layer, repair and optimization center, web/service interface layer, approval/gate/permission/human takeover layer, status system and status explanation system, failure/recovery/replanning/degradation, report/result qualification boundary, legacy pitfalls and prohibitions, OSS adoption/rejection rationale, glossary, and unified constraints.
- The tree also includes subsystem documents detailed enough for later implementation: VASP, Gaussian, MD, ML, literature/external sources/knowledge, and structure preparation/conversion.
- Each document explicitly states what it is, why it exists, what it owns, what it does not own, inputs, outputs, states, failure modes, recovery paths, approval points, automation boundaries, human takeover points, collaboration interfaces, partial-result limits, non-upgradable success boundaries, OSS lookup opportunities, legacy-port opportunities, and redesign-required areas.
- The design must preserve the current repo's single-state-center, evidence-ceiling, shared-infrastructure, and package-boundary rules while absorbing validated structural lessons from the legacy programs and official OSS references.
- No capability promotion, no implementation-complete claim, no real-compute claim, and no second executor/state-center architecture is introduced by this task.

Verification:

- `uv run python tools\verify_repo_contracts.py`
- PowerShell listing confirms the desktop design root exists and contains the expected top-level index plus subsystem document folders/files.
- PowerShell spot checks confirm the source-inventory document names the current-repo docs, legacy authority docs, and official OSS references used for the design.

Risk gate:

- Stop if the output drifts into an MVP, roadmap, or incomplete outline instead of an implementation mother set.
- Stop if the design creates a fifth executor, multiple formal state centers, or any path that lets chat/UI/dry-run/parser replay/remote receipt/model prediction/background literature masquerade as final scientific success.
- Stop if the design weakens current package boundaries, evidence ceilings, authorization discipline, or legacy/OSS comparison rules.
- Stop if the design silently copies legacy workflow architecture instead of extracting behavior and reassigning ownership under the new system skeleton.

### TASK-0059 Add local design KB vector indexer and slice retrieval gate

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/readiness/TASK-0059.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\DOC_INDEX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\06_治理与参考\19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\IMPLEMENTATION_QUEUE.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\09_CODEX_SLICE_PROMPTS\`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\07_附录\08_本机_远端_Codex工具能力审计_2026-06-22\`

Completion standard:

- `tools/design_kb.py refresh` regenerates `DOC_INDEX.yaml` from the current desktop document tree and then rebuilds the local SQLite index using either the SiliconFlow embedding API or a deterministic offline test provider.
- `tools/design_kb.py refresh-doc-index` can update `DOC_INDEX.yaml` without rebuilding SQLite when a metadata-only audit is needed.
- The indexer fails fast when `DOC_INDEX.yaml` references missing paths instead of silently dropping design documents.
- The indexer and verifier fail fast when the desktop document tree contains unindexed Markdown/YAML/JSON/TXT files, so new design docs cannot be silently omitted from retrieval.
- The `verify` command checks desktop tree path presence, SQLite DB presence, metadata consistency, provider/model match, document count, chunk count, priority counts, and DB chunk paths against the current document tree.
- The `query` command returns ranked chunks with path, heading, owner, priority, capability/slice refs, and previews so Codex can open original files instead of loading the whole tree.
- The `slice-gate` command blocks unknown slice IDs before embedding calls, and for registered slices returns must-read originals plus separate slice, tooling, OSS, legacy, and qualification-boundary searches.
- The tool remains a developer utility under `tools/`; production packages must not import it, and it must not become a second state center, product vector store, or scientific-evidence source.
- No API key, credential, license file, cluster account, host secret, or product runtime state is written into the repository.

Verification:

- `uv run ruff check tools\design_kb.py packages\chem_compute_core\tests\test_design_kb_tool.py`
- `uv run pytest packages\chem_compute_core\tests\test_design_kb_tool.py -q`
- `uv run python tools\design_kb.py refresh --docs-root "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树" --db "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\.kb\design_kb.sqlite" --provider siliconflow --model "Qwen/Qwen3-VL-Embedding-8B"`
- `uv run python tools\design_kb.py verify --docs-root "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树" --db "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\.kb\design_kb.sqlite" --provider siliconflow --model "Qwen/Qwen3-VL-Embedding-8B"`
- `uv run python tools\design_kb.py slice-gate SLICE-VASP-002 --provider siliconflow --model "Qwen/Qwen3-VL-Embedding-8B" --db "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\.kb\design_kb.sqlite" --top-k 3 --json`
- `uv run python tools\verify_repo_contracts.py`

Risk gate:

- Stop if retrieval output is treated as original-source reading, implementation approval, capability promotion, real compute evidence, or final scientific conclusion.
- Stop if the tool stores secrets, writes outside the explicit `.kb` runtime index path, imports into production packages, or duplicates product data-platform responsibilities.
- Stop if a missing `DOC_INDEX.yaml` path, unindexed document path, stale DB, unknown slice ID, provider/model mismatch, or absent embedding key is ignored.

### TASK-0060 Add project-owned MCP servers for design KB, legacy reuse, and local runtime

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/readiness/TASK-0060.md`
- `tools/design_kb.py`
- `tools/mcp/README.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\DOC_INDEX.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\07_附录\08_本机_远端_Codex工具能力审计_2026-06-22\`
- `D:\SYSTEM\Desktop\codex-main\chemistry_programs`
- `C:\Users\yangz\.codex\config.toml` as local operator registration target only

Completion standard:

- Project-owned MCP source exists under `tools/mcp/` and is suitable for GitHub distribution with the repository.
- Three MCP servers are exposed over stdio: `chem-design-kb`, `chem-legacy-reuse`, and `chem-local-runtime`.
- Project-owned wrapper scripts exist under `tools/mcp/wrappers/` and a project-owned installer can copy the complete MCP runtime into a user's Codex MCP directory.
- `tools/mcp/README.md` documents install/configuration steps and boundary rules for other users.
- The local machine has wrapper scripts under `C:\Users\yangz\.codex\mcp\`, an installed runtime copy under `C:\Users\yangz\.codex\mcp\chem-compute-project-mcp\`, and matching local Codex `config.toml` registrations.
- `chem-design-kb` exposes direct design KB verification/query/slice-gate/read actions.
- `chem-legacy-reuse` exposes direct legacy search/read/anchor/root actions.
- `chem-local-runtime` exposes direct registered local tool and Python environment calls, not just availability checks.
- No API keys, secrets, licenses, cluster account secrets, or local runtime outputs are committed.

Verification:

- `uv run ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_servers.py`
- `uv run pytest packages\chem_compute_core\tests\test_project_mcp_servers.py -q`
- Copied-wrapper stdio smoke test for `chem-design-kb`, `chem-legacy-reuse`, and `chem-local-runtime` returning expected `tools/list` names.
- Python TOML parse check confirms local Codex `config.toml` contains all three MCP registrations and `CHEM_COMPUTE_REPO_ROOT`.
- `uv run python tools\verify_repo_contracts.py`

Risk gate:

- Stop if a server exposes unrestricted arbitrary shell as the primary interface.
- Stop if local runtime calls are treated as final scientific success or capability promotion.
- Stop if MCP code becomes a second product state center or bypasses future authorization for real compute.
- Stop if copied local Codex config is treated as a Git-tracked project file.

### TASK-0061 Add project-owned MCP servers for WSL runtime, remote cluster, remote transfer, and VASPKIT/VTST

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/readiness/TASK-0061.md`
- `tools/mcp/README.md`
- `tools/mcp/chem_mcp_server.py`
- `packages/chem_compute_core/tests/test_project_mcp_servers.py`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\07_附录\08_本机_远端_Codex工具能力审计_2026-06-22\`
- `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\remote_vaspkit_smoke_service.py`
- `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\remote_backend_capability_probe_service.py`
- `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\bader_charge_postprocess_service.py`
- `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\remote\slurm.py`
- `C:\Users\yangz\.codex\config.toml` as local operator registration target only

Completion standard:

- Project-owned MCP source remains under `tools/mcp/` and the local Codex directory remains an installed runtime copy only.
- Four second-wave MCP servers are exposed over stdio: `chem-wsl-runtime`, `chem-remote-cluster`, `chem-remote-transfer`, and `chem-vaspkit-vtst`.
- The installer and wrappers register all seven project MCP servers for local Codex use.
- `chem-wsl-runtime` exposes direct WSL executable, shell, Python, and audited wrapper calls.
- `chem-remote-cluster` exposes direct SSH executable/shell/module calls, Slurm/PBS scheduler commands, remote log tailing, and an audited profile surface.
- `chem-remote-cluster` exposes stable parsed developer-query tools for Slurm queue, node status, job detail, bounded project-tree listing, and VASP progress snapshots.
- The MCP dispatcher accepts direct tool names plus Codex client-prefixed or concatenated tool names such as `mcp__chem_remote_cluster.remote_cluster_profile` and `mcp__chem_remote_clusterremote_cluster_profile`.
- `chem-remote-transfer` exposes direct scp, sftp, rsync, rclone, checksum, and remote packaging actions.
- `chem-vaspkit-vtst` exposes direct VASPKIT task/menu calls and VTST script calls across WSL, remote, and local-wrapper backends.
- Legacy remote/VASPKIT/Slurm behavior is used as reference only; no legacy package import path, CLI, runner framework, state store, or workflow architecture is reused.
- No secrets, license files, private cluster credentials, runtime outputs, scientific results, or local Codex config values are committed.

Verification:

- `uv run ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_servers.py`
- `uv run pytest packages\chem_compute_core\tests\test_project_mcp_servers.py -q`
- `uv run pytest packages\chem_compute_core\tests\test_project_mcp_servers.py -q -k "remote_cluster_mcp_accepts_client_prefixed_profile_tool_name or remote_cluster_stable_interfaces_parse_fixture_outputs"`
- `tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig`
- Copied-wrapper stdio smoke test for all seven project MCP servers returning expected `tools/list` counts.
- Python TOML parse check confirms local Codex `config.toml` contains all seven MCP registrations pointing at installed wrapper files.
- `uv run python tools\verify_repo_contracts.py`

Risk gate:

- Stop if an MCP output is treated as product state, capability promotion, artifact promotion, authorization proof, VASP completion, NEB proof, or final scientific success.
- Stop if remote SSH/scheduler/transfer calls are hidden behind local-runtime or design-KB MCPs instead of their own explicit server and side-effect boundary.
- Stop if stable remote-query helper output is treated as product runner state, compute-run promotion, or permission to mutate remote data.
- Stop if remote transfer success is interpreted as Chem Compute artifact-store ingestion or evidence-ledger promotion.
- Stop if VASPKIT/VTST setup/postprocess output is interpreted as a completed VASP calculation or accepted scientific conclusion.
- Stop if old remote runner/state/store workflow architecture is copied instead of wrapping direct developer tool actions.

### TASK-0024 Add CLI campaign dry-run inline spec receipt

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`
- relevant engine package `AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run --spec <json>` emits the same machine-readable dry-run receipt schema as `--spec-file <path>`.
- CLI code accepts exactly one of `--spec` or `--spec-file` when a spec source is supplied, parses inline JSON object values as CLI parameter errors when invalid, delegates receipt construction to `chem_compute_campaign.build_campaign_dry_run_cli_payload_from_spec`, and serializes successful output.
- Existing argument-based `campaign dry-run` behavior remains available when neither `--spec` nor `--spec-file` is supplied.
- Campaign code remains the owner of spec validation and dry-run receipt construction; no new schema engine, provider call, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS inline JSON parsing alternatives, and legacy dry-run manifest alternatives are compared and recorded.

Verification:

- CLI `campaign dry-run --spec` unit tests with JSON output assertions.
- Existing `campaign dry-run --spec-file` and argument-mode tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, live provider calls, plugin renderer calls beyond existing dry-run registration, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, a duplicated schema/workflow engine, a duplicated knowledge store, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0025 Align campaign spec engine ID with VASP plugin registration

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- Campaign plan and validation payload tests use the canonical registered VASP dry-run plugin ID `vasp.default`.
- Campaign-owned spec validation rejects non-canonical VASP dry-run engine IDs before a spec can be treated as valid.
- Existing dry-run receipt `--spec` / `--spec-file` behavior remains green with the same canonical engine ID.
- No engine alias layer, legacy import bridge, new schema engine, live provider call, plugin renderer call, runner submission, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS schema/validation alternatives, and legacy manifest/schema alternatives are compared and recorded.

Verification:

- Campaign plan/validation unit tests with canonical engine ID and non-canonical rejection assertion.
- CLI campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires accepting legacy engine IDs, preserving incompatible import paths or CLIs, adding a compatibility alias/bridge, real compute, SSH, SLURM, live provider calls, plugin renderer calls, runner submission, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated schema/workflow engines, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0026 Align campaign spec method profile with VASP dry-run profile

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- Campaign plan and validation payload tests use the canonical VASP dry-run method profile ID `vasp.dry_run.skeleton.v1`.
- Campaign-owned spec validation rejects unsupported VASP method profile IDs before a spec can be treated as valid.
- Existing dry-run receipt `--spec` / `--spec-file` behavior remains green with the same canonical method profile ID.
- No method-profile alias layer, legacy import bridge, new schema engine, live provider call, plugin renderer call, runner submission, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS schema/validation alternatives, and legacy manifest/schema alternatives are compared and recorded.

Verification:

- Campaign plan/validation unit tests with canonical method profile ID and unsupported-profile rejection assertion.
- CLI campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires accepting legacy method profile IDs, silently changing scientific defaults, adding a compatibility alias/bridge, real compute, SSH, SLURM, live provider calls, plugin renderer calls, runner submission, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated schema/workflow engines, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0027 Align campaign spec literature provider with Crossref dry-run provider

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- Campaign plan and validation payload tests use the current Crossref dry-run provider ID `provider.crossref`.
- Campaign-owned spec validation rejects unsupported literature provider IDs before a spec can be treated as valid.
- Existing dry-run receipt `--spec` / `--spec-file` behavior remains green with the same canonical provider ID.
- No provider alias layer, legacy import bridge, new schema engine, live provider call, plugin renderer call, runner submission, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, official/API provider alternatives, OSS schema/validation alternatives, and legacy manifest/schema alternatives are compared and recorded.

Verification:

- Campaign plan/validation unit tests with canonical provider ID and unsupported-provider rejection assertion.
- CLI campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires accepting legacy provider IDs, live provider calls, provider alias/migration bridges, secrets, real compute, SSH, SLURM, plugin renderer calls, runner submission, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated schema/workflow engines, duplicated source/provider registries, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0028 Propagate campaign spec literature rows into dry-run receipt

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run --spec` and `--spec-file` receipts render the Crossref dry-run request preview with the validated `literature_query.rows` value from the campaign spec.
- Argument-mode `chem-compute campaign dry-run` keeps the existing default Crossref dry-run row count of `5`.
- Campaign-owned spec validation remains the owner of rows parsing and rejects invalid row values before receipt construction.
- No schema engine, provider alias layer, live provider call, plugin renderer call beyond existing dry-run registration, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, official/API provider behavior, OSS schema/validation alternatives, and legacy manifest/schema alternatives are compared and recorded.

Verification:

- Campaign/CLI dry-run tests assert spec rows are propagated into the Crossref dry-run request preview.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires live provider calls, accepting invalid row values, a generalized schema engine, provider aliases, real compute, SSH, SLURM, plugin renderer calls beyond existing dry-run registration, runner submission, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated workflow/source/provider systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0029 Require positive literature rows in campaign specs

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- Campaign-owned spec validation rejects `literature_query.rows` values below `1` before plan, validation, or dry-run receipt construction.
- Valid positive `literature_query.rows` values continue to appear in campaign plan payloads, validation payloads, and Crossref dry-run request previews.
- Argument-mode `chem-compute campaign dry-run` keeps the existing default Crossref dry-run row count of `5`.
- No schema engine, provider alias layer, live provider call, plugin renderer call beyond existing dry-run registration, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, official/API provider behavior, OSS schema/validation alternatives, and legacy manifest/schema alternatives are compared and recorded.

Verification:

- Campaign spec validation RED/GREEN test rejects `literature_query.rows=0`.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires live provider calls, accepting zero or negative row values, generalized schema engines, provider aliases, real compute, SSH, SLURM, plugin renderer calls beyond existing dry-run registration, runner submission, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated workflow/source/provider systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0030 Propagate campaign spec requested properties into dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run --spec` and `--spec-file` receipts expose the validated `task.requested_properties` list from the campaign spec in the dry-run receipt payload.
- Spec-derived dry-run receipt construction builds the underlying `CalculationTask` with the same requested properties validated by the campaign spec parser.
- Argument-mode `chem-compute campaign dry-run` keeps the existing default requested property of `dry_run_input_wiring`.
- Campaign code remains the owner of spec validation and receipt construction; CLI code remains a thin parser/serializer.
- No schema engine, provider alias layer, live provider call, plugin renderer call beyond existing dry-run registration, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS schema/workflow alternatives, and legacy manifest/schema alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts spec-derived requested properties appear in the receipt payload.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires live provider calls, generalized schema engines, provider aliases, real compute, SSH, SLURM, plugin renderer calls beyond existing dry-run registration, runner submission, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated workflow/source/provider systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0031 Expose engine metadata in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose an `engine` payload with the registered engine ID, engine family, and method profile ID used to build the dry-run `CalculationTask`.
- Spec-derived receipts keep the same canonical VASP dry-run engine ID and method profile already validated by the campaign spec parser.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No schema engine, engine alias layer, live provider call, plugin renderer call beyond existing dry-run registration, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS schema/workflow alternatives, and legacy manifest/schema alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts engine metadata appears in the receipt payload.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires accepting legacy engine IDs, engine aliases, generalized schema engines, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated workflow/plugin systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0032 Expose method profile in campaign dry-run task payloads

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose the dry-run `task.method_profile_id` used to build the underlying `CalculationTask`.
- Spec-derived receipts keep the same canonical VASP dry-run method profile already validated by the campaign spec parser.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No schema engine, method-profile alias layer, live provider call, plugin renderer call beyond existing dry-run registration, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS schema/workflow alternatives, and legacy manifest/schema alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts task method-profile metadata appears in the receipt payload.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires accepting legacy method-profile IDs, method-profile aliases, generalized schema engines, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated workflow/plugin systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0033 Expose workflow node details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose `workflow.nodes` entries with each node ID, core task reference ID/type, and dependency list from the existing dry-run `WorkflowGraph`.
- Existing dry-run receipt `workflow.node_ids` and `workflow.edges` remain unchanged.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No workflow engine, schema engine, live provider call, plugin renderer call beyond existing dry-run registration, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS workflow/schema alternatives, and legacy manifest/workflow alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts workflow node details appear in the receipt payload.
- CLI dry-run tests assert the public command preserves workflow node details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a workflow engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated workflow/provenance/plugin systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0034 Expose evidence traceability refs in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `EvidenceRecord` traceability details: artifact refs, artifact roles, gate refs, gate statuses, and provenance event refs.
- Existing dry-run receipt `evidence.evidence_id`, `level`, `claim_eligibility`, and `limitations` remain unchanged.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No artifact store, provenance store, workflow engine, schema engine, live provider call, plugin renderer call beyond existing dry-run registration, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS provenance/traceability alternatives, and legacy manifest/provenance alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts evidence traceability refs appear in the receipt payload.
- CLI dry-run tests assert the public command preserves evidence traceability refs.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires an artifact store, provenance store, workflow engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0035 Expose input bundle preview in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `MaterializedInputBundle` details: task ID, workdir string, command preview list, and artifact count.
- Existing dry-run receipt task, run, workflow, and evidence payloads remain unchanged.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new plugin renderer call beyond the existing dry-run registration path, artifact store, provenance store, workflow engine, schema engine, live provider call, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS input-bundle/provenance alternatives, and legacy manifest/input-preview alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts input bundle preview details appear in the receipt payload.
- CLI dry-run tests assert the public command preserves input bundle preview details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires plugin renderer calls beyond the current dry-run registration path, artifact writes, an artifact store, a provenance store, workflow engine, generalized schema engine, live provider calls, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0036 Expose validation gate details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `CampaignDryRunReceipt.validation_gate` details: gate ID, status, severity, message, evidence refs, blockers, and recommendations.
- Existing dry-run receipt task, run, workflow, evidence, and input bundle payloads remain unchanged.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new validator registry, validation engine, schema engine, plugin renderer call beyond the existing dry-run registration path, artifact store, provenance store, workflow engine, live provider call, runner implementation, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS validation/provenance alternatives, and legacy manifest/validation alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts validation gate details appear in the receipt payload.
- CLI dry-run tests assert the public command preserves validation gate details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new validator registry, validation engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0037 Expose runner gate details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `NoOpRunReceipt.authorization_gate` and `resource_budget_gate` details: gate ID, status, severity, message, evidence refs, blockers, and recommendations.
- Existing dry-run receipt task, run, workflow, evidence, input bundle, and validation gate payloads remain unchanged.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new runner implementation, authorization system, validator registry, validation engine, schema engine, plugin renderer call beyond the existing dry-run registration path, artifact store, provenance store, workflow engine, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS workflow/runner validation alternatives, and legacy runner/manifest validation alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts runner gate details appear in the receipt payload.
- CLI dry-run tests assert the public command preserves runner gate details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new runner, authorization system, validator registry, validation engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated runner/authorization/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0038 Expose run observation details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/16_OBSERVABILITY_AND_OPERATIONS.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `NoOpRunReceipt.submitted_observation` and `completed_observation` details: run ID, status, observed-at timestamp, and message.
- Existing dry-run receipt task, run status, workflow, evidence, input bundle, validation gate, and runner gate payloads remain unchanged except for the new observation details.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new runner implementation, observability backend, event store, schema engine, plugin renderer call beyond the existing dry-run registration path, artifact store, provenance store, workflow engine, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS workflow/runner observability alternatives, and legacy runner/manifest observation alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts submitted and completed run observation details appear in the receipt payload.
- CLI dry-run tests assert the public command preserves submitted and completed run observation details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new runner, observability backend, event store, authorization system, validator registry, validation engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated runner/authorization/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0039 Expose run artifact receipt details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/16_OBSERVABILITY_AND_OPERATIONS.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `NoOpRunReceipt.artifact_receipts` details: artifact ID, URI, SHA-256, byte size, media type, role, and producing run ID.
- Existing dry-run receipt task, run status, run observations, workflow, evidence, input bundle, validation gate, and runner gate payloads remain unchanged except for the new artifact receipt details.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new artifact store, provenance store, runner implementation, observability backend, event store, schema engine, plugin renderer call beyond the existing dry-run registration path, workflow engine, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS artifact/provenance receipt alternatives, and legacy runner/manifest artifact alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts run artifact receipt details appear in the receipt payload.
- CLI dry-run tests assert the public command preserves run artifact receipt details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new artifact store, provenance store, runner, observability backend, event store, authorization system, validator registry, validation engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated runner/authorization/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0040 Expose run provenance event details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/16_OBSERVABILITY_AND_OPERATIONS.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `NoOpRunReceipt.provenance_events` details: event ID, kind, occurred-at timestamp, task ref, run ref, authorization ref, artifact refs, gate refs, parent event refs, and metadata.
- Existing dry-run receipt task, run status, run observations, run artifact receipts, workflow, evidence, input bundle, validation gate, and runner gate payloads remain unchanged except for the new provenance event details.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new provenance store, event bus, artifact store, runner implementation, observability backend, schema engine, plugin renderer call beyond the existing dry-run registration path, workflow engine, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS provenance/event serialization alternatives, and legacy runner/manifest provenance alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts run provenance event details appear in the receipt payload.
- CLI dry-run tests assert the public command preserves run provenance event details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new provenance store, event bus, artifact store, runner, observability backend, authorization system, validator registry, validation engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated runner/authorization/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0041 Expose compute run registry entry details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/16_OBSERVABILITY_AND_OPERATIONS.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `NoOpRunReceipt.registry_entry` details as a structured `run.registry_entry` payload: run ID, authorization ID, task ID, operator, runner profile, command job, started timestamp, finished timestamp, status, artifact IDs, notes, and markdown row.
- Existing dry-run receipt task, run status, run observations, run artifact receipts, run provenance events, workflow, evidence, input bundle, validation gate, and runner gate payloads remain unchanged except for making `run.registry_entry` structured.
- The existing markdown row remains available under `run.registry_entry.markdown_row` for compatibility with prior dry-run outputs.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new compute-run registry store, runner implementation, observability backend, event store, schema engine, plugin renderer call beyond the existing dry-run registration path, workflow engine, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS workflow/run-record serialization alternatives, and legacy runner/manifest registry alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts structured compute run registry entry details appear in the receipt payload while preserving the markdown row.
- CLI dry-run tests assert the public command preserves structured registry entry details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new compute-run registry store, runner, observability backend, event store, authorization system, validator registry, validation engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated runner/authorization/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0042 Expose claim release policy details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `CampaignDryRunReceipt.claim_release_policy` details as a structured `claim.release_policy` payload: policy ID, version, minimum eligibility by state, background-only levels, and engineering-only levels.
- Existing dry-run receipt task, run, workflow, evidence, input bundle, validation gate, runner gate, and claim payloads remain unchanged except for making `claim.release_policy` structured instead of exposing only `release_policy_id`.
- The receipt continues to state draft-only claim release and dry-run evidence ceilings.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new policy engine, claim-review workflow, validator registry, schema engine, knowledge store, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, accepted/external scientific claim eligibility, or claim release is added.
- Current Chem Compute contracts, OSS/official policy-decision alternatives, and legacy claim/manifest policy alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts structured claim release policy details appear in the receipt payload while preserving draft-only release.
- CLI dry-run tests assert the public command preserves structured claim release policy details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new policy engine, claim-review workflow, validator registry, validation engine, generalized schema engine, knowledge store, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated claim/evidence/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0043 Expose draft claim evidence binding details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `CampaignDryRunReceipt.draft_claim` binding details in the `claim` payload: claim ID, version, state, text, evidence refs, release policy ref, limitations, and structured release policy details.
- Existing dry-run receipt task, run, workflow, evidence, input bundle, validation gate, runner gate, and safety payloads remain unchanged except for adding the draft claim binding fields.
- The receipt continues to state draft-only claim release and dry-run evidence ceilings.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new claim store, claim-review workflow, policy engine, validator registry, schema engine, knowledge store, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, accepted/external scientific claim eligibility, or claim release is added.
- Current Chem Compute contracts, OSS/official claim/evidence serialization alternatives, and legacy claim/manifest alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts draft claim evidence binding details appear in the receipt payload while preserving draft-only release.
- CLI dry-run tests assert the public command preserves draft claim evidence binding details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new claim store, claim-review workflow, policy engine, validator registry, validation engine, generalized schema engine, knowledge store, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated claim/evidence/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0044 Expose knowledge projection graph details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing in-memory `DryRunClaimEvidenceProjection` graph details under `knowledge_projection`: nodes with node ID, type, ref, and metadata; edges with source node ID, target node ID, type, optional evidence ref, and metadata.
- Existing `knowledge_projection.projection_id`, node count, edge count, claim-support gate, limitations, and dry-run safety payloads remain unchanged.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new knowledge store, graph database, vector store, claim store, claim-review workflow, policy engine, validator registry, schema engine, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, accepted/external scientific claim eligibility, or claim release is added.
- Current Chem Compute contracts, OSS/official knowledge graph serialization alternatives, and legacy claim/manifest graph alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts knowledge projection graph details appear in the receipt payload while preserving counts and draft-only release.
- CLI dry-run tests assert the public command preserves knowledge projection graph details.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new knowledge store, graph database, vector store, claim store, claim-review workflow, policy engine, validator registry, validation engine, generalized schema engine, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, duplicated knowledge/claim/evidence/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0045 Expose evidence descriptive metadata in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `CampaignDryRunReceipt.evidence_record` descriptive fields in the `evidence` payload: summary, extraction method, confidence, and metadata.
- Existing dry-run receipt task, run, workflow, input bundle, validation gate, runner gate, claim, knowledge projection, safety payloads, evidence refs, evidence limitations, and evidence level/claim eligibility remain unchanged except for adding those descriptive evidence fields.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new evidence ledger, provenance store, schema engine, validator registry, knowledge store, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, accepted/external scientific claim eligibility, or claim release is added.
- Current Chem Compute contracts, OSS/official evidence/provenance serialization alternatives, and legacy claim/manifest alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts evidence descriptive metadata appears in the receipt payload while preserving dry-run evidence ceilings.
- CLI dry-run tests assert the public command preserves evidence descriptive metadata.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new evidence ledger, provenance store, artifact store, schema engine, validator registry, validation engine, knowledge store, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, claim release, duplicated evidence/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0046 Expose gate metric details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `GateResult.metrics` values as structured `metrics` maps for the top-level `validation_gate` and each `runner_gates` payload.
- Each metric serializes the existing core `Quantity` fields: kind, value, unit, and uncertainty.
- Existing dry-run receipt task, run, workflow, input bundle, validation gate, runner gate, claim, knowledge projection, safety payloads, evidence refs, evidence limitations, and evidence level/claim eligibility remain unchanged except for adding gate metrics.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new validator registry, validation engine, schema engine, evidence ledger, provenance store, artifact store, knowledge store, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, accepted/external scientific claim eligibility, or claim release is added.
- Current Chem Compute contracts, OSS/official gate-result serialization alternatives, and legacy validation/manifest alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts validation and runner gate metrics appear in the receipt payload as structured maps while preserving existing gate fields and dry-run evidence ceilings.
- CLI dry-run tests assert the public command preserves structured gate metric maps.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new validator registry, validation engine, generalized schema engine, evidence ledger, provenance store, artifact store, knowledge store, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, claim release, duplicated evidence/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0047 Expose knowledge claim-support gate details in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing `DryRunClaimEvidenceProjection.claim_support_gate` details as the full shared `GateResult` payload under `knowledge_projection.claim_support_gate`: gate ID, status, severity, message, evidence refs, blockers, recommendations, and metrics.
- Existing knowledge projection ID, node count, edge count, nodes, edges, limitations, dry-run safety payloads, draft-only claim release, and evidence ceilings remain unchanged except for expanding `claim_support_gate`.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No new knowledge store, graph database, vector store, claim store, claim-review workflow, policy engine, validator registry, validation engine, schema engine, live provider call, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, accepted/external scientific claim eligibility, or claim release is added.
- Current Chem Compute contracts, OSS/official gate/provenance serialization alternatives, and legacy claim/manifest gate alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts `knowledge_projection.claim_support_gate` exposes the full `GateResult` payload while preserving projection graph details and draft-only release.
- CLI dry-run tests assert the public command preserves full knowledge claim-support gate details for argument-mode, `--spec`, and `--spec-file` receipts.
- Existing campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a new knowledge store, graph database, vector store, claim store, claim-review workflow, policy engine, validator registry, validation engine, generalized schema engine, evidence ledger, provenance store, live provider calls, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, claim release, duplicated knowledge/claim/evidence/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0048 Expose literature provider metadata in campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/17_SECURITY_AND_SECRETS.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/adr/ADR-0013-provider-secret-source-registry.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`

Completion standard:

- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose existing Crossref dry-run `SourceProvider` details under `literature.provider`: provider ID, name, kind, base URL, capabilities, auth scheme, redacted secret refs without secret values, license note, rate-limit note, terms URL, docs URL, selected option, selection reason, and metadata.
- Existing `literature.provider_id`, request method, request URL, request params, redaction flag, evidence ID, record count, dry-run safety payloads, draft-only claim release, and evidence ceilings remain unchanged except for adding `literature.provider`.
- Campaign code remains the owner of receipt construction; CLI code remains a thin parser/serializer.
- No live provider call, source registry implementation, source store, schema engine, secret value exposure, knowledge store, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, accepted/external scientific claim eligibility, or claim release is added.
- Current Chem Compute contracts, official/OSS provider metadata serialization alternatives, and legacy provider/manifest metadata alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN test asserts `literature.provider` exposes the existing `SourceProvider` payload while preserving request preview and dry-run safety fields.
- CLI dry-run tests assert the public command preserves literature provider metadata for argument-mode, `--spec`, and `--spec-file` receipts.
- Existing Crossref adapter, campaign plan, validation, and dry-run tests remain green.
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest packages\chem_compute_lit\tests\test_crossref_dry_run_adapter.py -q`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a live provider call, source registry implementation, source store, schema engine, secret value exposure, knowledge store, graph database, vector store, claim store, claim-review workflow, policy engine, validator registry, validation engine, generalized evidence ledger, provenance store, plugin renderer calls beyond existing dry-run registration, real compute, SSH, SLURM, runner submission beyond the existing local no-op runner, database/object-store/vector-store writes, queue consumers, persistent campaign state, accepted/external scientific claim eligibility, claim release, duplicated source/provider/knowledge/evidence/validation/artifact/provenance/workflow systems, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0049 Shift task selection to capability-slice workflow

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`
- `docs/execution/DECISION_LOG.md`
- `docs/execution/RISK_REGISTER.md`

Completion standard:

- Existing repository instructions prioritize real capability slices over standalone receipt-field, metadata-only, ledger-only, rename-only, or process-document tasks.
- Task creation rules require fixture/replay/dry-run/mock/authorized-compute acceptance, an internal object or adapter output, and one observable evidence/provenance/gate/CLI/API result for implementation work.
- The active queue contains the governance task and next real-capability candidates instead of another sequence of receipt-field tasks.
- No new workflow document, ADR, package boundary, implementation code, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, or external dependency is added.

Verification:

- `uv run python tools\verify_repo_contracts.py`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the change weakens real-compute authorization, evidence ceilings, package boundaries, legacy/OSS comparison requirements, required ledgers, or repository verification.

### TASK-0050 Extend VASP OSZICAR fixture replay with convergence summary

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `packages/chem_compute_vasp/AGENTS.md`

Completion standard:

- `chem_compute_vasp.replay_oszicar_fixture` parses fixture OSZICAR ionic-step rows and their preceding electronic-step traces into a structured convergence summary without adding any live VASP execution path.
- The parsed result exposes observable convergence fields for fixture replay consumers, including completed ionic-step count, latest completed ionic-step SCF iteration count, recent electronic step counts, and an explicit convergence summary for the latest ionic step.
- The fixture replay gate and parser-replay evidence metadata reflect the convergence summary while preserving parser-replay evidence ceilings and no-real-compute limits.
- Existing `ParserFixtureReplay` ownership stays in `chem_compute_vasp`; no new core parser framework, validator registry, artifact store, provenance store, runner, CLI surface, real compute path, or campaign wiring is added in this task.
- Current Chem Compute contracts, official/OSS OSZICAR parsing references, and legacy VASP parser behavior are compared and recorded.

Verification:

- VASP fixture replay RED/GREEN test asserts ionic/electronic convergence summary fields and parser-replay gate/evidence metadata on the existing converged fixture.
- `uv run pytest packages/chem_compute_vasp/tests/test_fixture_replay.py -q`
- `uv run pytest packages/chem_compute_vasp -q`
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires live VASP execution, a generalized parser framework, a validator registry, a new evidence/provenance/artifact storage system, campaign dry-run integration, runner changes, secret handling, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim support, or production imports from legacy/tools/tests/examples.

### TASK-0052 Add fixture-backed Crossref record normalization summary

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `packages/chem_compute_lit/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_cli/AGENTS.md`

Completion standard:

- `chem_compute_lit.CrossrefDryRunAdapter.search_works()` returns fixture-backed normalized record summaries for a small Crossref works sample without any live network call or secret value.
- The normalized output includes observable source record fields, quality notes, and a record-summary payload while preserving the existing request preview, provider metadata, `EvidenceLevel.DRY_RUN`, and `ClaimEligibility.ENGINEERING_VALIDATION`.
- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose the normalized literature records and quality notes under `literature` while preserving request preview, provider metadata, draft-only claim release, and no-network safety flags.
- Existing package boundaries remain unchanged: `chem_compute_lit` owns fixture-backed provider normalization, `chem_compute_campaign` owns receipt construction, and `chem_compute_cli` remains a thin parser/serializer.
- No live Crossref request, source registry implementation, persistent source store, schema engine, secret value exposure, knowledge-store write, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, or accepted/external scientific claim release is added.
- Current Chem Compute contracts, official/OSS Crossref client alternatives, and legacy provider/manifest alternatives are compared and recorded.

Verification:

- Crossref adapter RED/GREEN test asserts fixture-backed normalized records, quality notes, and dry-run evidence metadata.
- Campaign dry-run RED/GREEN tests assert normalized literature records and quality notes appear in argument-mode and spec-derived receipts.
- CLI dry-run tests assert the public command preserves normalized literature records and quality notes.
- `uv run pytest packages\chem_compute_lit\tests\test_crossref_dry_run_adapter.py -q`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires a live provider call, source registry implementation, persistent source store, generalized schema engine, secret value exposure, knowledge-store write, claim-review workflow, policy engine, runner changes, plugin renderer changes, real compute, SSH, SLURM, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated source/provider/evidence infrastructure, direct engine imports in CLI, or production imports from legacy/tools/tests/examples.

### TASK-0053 Bind VASP parser replay evidence into campaign dry-run

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`

Completion standard:

- `chem_compute_campaign.orchestrate_campaign_dry_run()` drives the current plugin path through collect/parse for the VASP dry-run skeleton and consumes fixture-backed parser replay evidence in addition to the existing validation/no-op-run evidence.
- Campaign dry-run evidence preserves `EvidenceLevel.DRY_RUN` and `ClaimEligibility.ENGINEERING_VALIDATION`, but now exposes parser-replay provenance and parser-quality gate linkage in the main receipt evidence payload and an observable parser replay sub-payload.
- `chem-compute campaign dry-run` argument-mode, `--spec`, and `--spec-file` receipts expose parser replay details without changing draft-only claim release, no-network safety flags, or introducing real compute.
- Existing package boundaries remain unchanged: `chem_compute_vasp` owns fixture replay parsing, `chem_compute_campaign` owns orchestration/evidence binding, `chem_compute_cli` remains a thin parser/serializer, and no new core workflow/evidence framework is added.
- No live VASP execution, generalized parser framework, new artifact/provenance store, runner change, schema engine, knowledge-store write, queue consumer, or accepted/external scientific claim release is added.
- Current Chem Compute contracts, official/OSS workflow provenance references, and legacy parser/workflow alternatives are compared and recorded.

Verification:

- Campaign dry-run RED/GREEN tests assert parser replay evidence is consumed in orchestration receipts and visible in CLI payloads.
- Existing VASP fixture replay tests remain green.
- `uv run pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py -q`
- `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`
- `uv run pytest packages\chem_compute_vasp\tests\test_fixture_replay.py -q`
- `uv run python tools\verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires live VASP execution, a generalized parser/evidence framework, new artifact/provenance storage, runner changes, schema engines, knowledge-store writes, queue consumers, accepted/external scientific claim eligibility, duplicated workflow/evidence infrastructure, direct engine imports in CLI outside approved plugin interfaces, or production imports from legacy/tools/tests/examples.

### TASK-0055 Audit current completed tasks for dependency, closure, and promotion readiness

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/00_PROJECT_CHARTER.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/execution/README.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/RISK_REGISTER.md`
- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`

Completion standard:

- Historical completed-task status is reconciled against current capability maturity, validation level, evidence ceiling, and downstream usability.
- `CAPABILITY_REGISTRY.md` records a concise audit snapshot showing which capabilities are usable only as fixture/unit/candidate upstreams and which older dry-run integrations cannot bypass the C2 ResearchDecisionPackage gate.
- `TASK-0056` is made ready for queue resequencing after the audit, without promoting product capabilities or changing production code.
- No new documentation file, product runtime dependency, package boundary, scientific default, real compute path, or capability promotion is added.

Verification:

- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0055 --include-git-status --json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the audit weakens evidence ceilings, treats completed tasks as promoted capabilities, starts downstream implementation before resequencing, changes product code, or bypasses `ResearchDecisionPackage` for TaskGraph/final-input/real-compute paths.

### TASK-0056 Re-sequence near-term queue by closed-loop distance reduction

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/00_PROJECT_CHARTER.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/execution/README.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/RISK_REGISTER.md`
- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`

Completion standard:

- Near-term task order is derived from the `TASK-0055` capability audit snapshot, current priority lane, dependency gates, closure gates, and mock/dry-run debt.
- The next mainline task states closure level before/after, dominant risk, observable acceptance path, and narrow validation command before implementation begins.
- Queue updates prefer upstream closure, debt retirement, and promotion readiness over downstream receipt-field, MCP-completeness, UI/API/report, or engine-expansion work.
- No product code is changed unless the resequenced task explicitly authorizes a separate implementation slice.

Verification:

- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0056 --include-git-status --json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if resequencing promotes unit/fixture/dry-run capabilities by implication, starts `TASK-0051` before dependency/closure gates pass, selects ledger-only cleanup ahead of mainline closure work, or weakens real-compute/evidence/authorization boundaries.

### TASK-0076 Add ResearchDecisionPackage-gated local execution readiness package

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_ops/AGENTS.md`
- `packages/chem_compute_knowledge/AGENTS.md`

Completion standard:

- A package-owned local execution-readiness package consumes `ResearchDecisionPackageModel` / `CampaignSpecModel` / `WorkflowGraph` refs, TaskCenter admission records, StateExplanation records, authorization ticket refs, artifact/provenance expectation refs, evidence expectation refs, and qualification ceilings into one inspectable fixture-level object.
- The package has no persistent state store, queue consumer, runner handle, remote submit receipt, final VASP/Gaussian/MD/ML input, artifact/provenance store write, evidence ledger write, claim release, accepted/external scientific claim, or capability promotion.
- Closure level moves only from fragmented L1/L2 unit/contract fixture seeds to L3 fixture-level local integration for the readiness package; it does not claim closed-loop execution, real compute, or production downstream usability.
- `TASK-0051` can become ready only after this package gives the VASP preview slice an explicit ResearchDecisionPackage-gated readiness path.
- Current Chem Compute abstractions and mature official/OSS alternatives for DTO/schema validation are checked before implementation; reuse decisions are recorded without adding dependencies unless the selected path needs one.

Verification:

- RED/GREEN ops test asserts an admitted ResearchDecisionPackage-gated TaskGraph fixture builds the readiness package with TaskCenter/StateExplanation refs, authorization refs, artifact/provenance expectation refs, evidence expectation refs, and qualification ceilings.
- RED/GREEN ops test asserts missing ResearchDecisionPackage or method/modeling/parameter refs block readiness and preserve next actions.
- Forbidden-output test asserts no runner handles, remote submit receipts, final domain inputs, persistent store writes, claim release, scientific conclusions, final success, or promotion fields are emitted.
- `uv run pytest packages\chem_compute_ops\tests\test_task_center_admission.py packages\chem_compute_campaign\tests\test_research_decision.py -q`
- `uv run python tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the slice needs real compute, SSH/SLURM mutation, runner submission, persistent StateCenter/TaskCenter service, event stream, queue consumer, database/object-store/vector-store writes, artifact/provenance store writes, evidence ledger writes, final domain input rendering, claim release, accepted/external scientific claims, capability promotion, direct engine imports in CLI, production imports from tools/tests/examples/legacy code, or a new workflow/orchestration framework.

### TASK-0077 Bind TaskCenter readiness into campaign dry-run receipt

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_ops/AGENTS.md`

Task readiness note:

- task_execution_status: `integration_ready`
- dependency_gate: pass for fixture-local use of existing `ResearchDecisionPackageModel`, `CampaignSpecModel`, core `WorkflowGraph`, and ops `LocalExecutionReadinessPackageModel`; fail for any persistent TaskCenter/StateCenter service, runner dispatch, final input compilation, artifact/provenance store authority, evidence-ledger authority, or claim release.
- closure_gate: before = `L3_fixture_local_execution_readiness` exists only in ops tests; after = the same readiness package can be carried by campaign dry-run receipts, evidence metadata, and CLI payloads as inspectable engineering evidence. This does not become closed-loop execution or real compute.
- mock_debt_gate: dry-run/no-op runner/parser-replay debt remains declared; this task exposes readiness refs and forbidden outputs only, and cannot retire final input, runner, store, or claim debt.
- mainline_eligibility: eligible because it connects the ResearchDecisionPackage-gated TaskGraph readiness package from `TASK-0076` into the current campaign dry-run observable path, reducing closed-loop distance more than another isolated receipt-field update.
- allowed_action_mode: `integration_allowed`
- capability_promotion_target: no promotion; update downstream usability of campaign dry-run receipt and local execution readiness only.

Completion standard:

- `CampaignDryRunSpec` / `CampaignDryRunReceipt` can carry a package-owned TaskCenter readiness object supplied by ops without duplicating TaskCenter admission logic in campaign.
- Dry-run evidence metadata records the readiness package id, admission state, TaskCenter admission/state refs, StateExplanation ref/current state, ResearchDecisionPackage ref, TaskGraph ref, node readiness, blockers, next actions, expectation refs, and qualification ceiling.
- Campaign CLI dry-run payload serializes the readiness package when supplied and omits it when absent; existing default dry-run behavior remains compatible.
- No persistent state store, queue consumer, runner dispatch beyond local no-op, remote submit receipt, final VASP/Gaussian/MD/ML input, filesystem input write, artifact/provenance store write, evidence ledger write, claim release, accepted/external scientific claim, real compute, or capability promotion is added.
- Current Chem Compute abstractions and mature official/OSS alternatives for workflow/readiness/state DTOs are checked before implementation; reuse decisions are recorded without adding dependencies unless the selected path needs one.

Verification:

- RED/GREEN campaign orchestration test asserts an ops readiness package is preserved on `CampaignDryRunReceipt` and mirrored into evidence metadata without forbidden execution outputs.
- RED/GREEN CLI payload test asserts supplied readiness metadata is serialized and default dry-run payloads remain no-real-compute.
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_campaign -q`
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_ops\tests\test_task_center_admission.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the slice creates a persistent TaskCenter/StateCenter service, imports developer tools/design tree into production packages, duplicates ops TaskCenter logic in campaign, changes scientific defaults, adds a workflow engine, requires live providers, executes real compute, writes final inputs, mutates remote/cluster state, bypasses ResearchDecisionPackage refs, or presents readiness metadata as dispatch approval or scientific acceptance.

### TASK-0078 Add VASP task family intake decision slice

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `packages/chem_compute_vasp/AGENTS.md`

Implementation Evidence Check:

- capability_id: `capability.vasp.task_family_intake`
- slice_id: `SLICE-VASP-001`
- slice_card: `08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md`
- acceptance_matrix_entry_found: true; required command is `uv run pytest packages/chem_compute_vasp/tests/test_task_family_intake.py -q`
- slice_card_function_signature_found: true for `classify_vasp_task_family(request: VaspTaskFamilyIntakeRequest) -> VaspTaskFamilyDecision`
- model_field_spec_refs_checked: checked `02B_MODEL_FIELD_SPEC.yaml` for global no-upgrade and VASP final-input gates; no dedicated `VaspTaskFamilyDecision` row is present, so this slice is constrained by the slice card and acceptance matrix only.
- legacy_anchor_ids_checked: `legacy.vasp.task_family_intake.templates` is present in the design anchor map; local `D:\SYSTEM\Desktop\vasp_calculDFT` was not present during this round, so no legacy code was copied.
- oss_reference_ids_checked: `oss.pymatgen`, `oss.ase`, and `oss.atomate2.semantic_reference` checked; no dependency is added because this slice is a pure text/DTO classifier.
- target_files_allowed: `packages/chem_compute_vasp/src/chem_compute_vasp/task_families.py`
- test_files_allowed: `packages/chem_compute_vasp/tests/test_task_family_intake.py`
- fixture_files_allowed: `fixtures/vasp/task_family_intake_minimal.json`
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture/local-preview only; no final success, no accepted claim, no scientific conclusion.

Task readiness note:

- task_execution_status: `implementation_ready`
- dependency_gate: pass for fixture-local mission/goal text intake through existing core `MissionModel` and campaign research-decision mission dict patterns; fail for any claim that a standalone MissionService, persistent StateCenter truth, executable TaskGraph, VASP input compile, runner dispatch, or real compute path exists.
- closure_gate: before = VASP input preview compile is blocked by missing task-family intake; after = `chem_compute_vasp` can produce a bounded task-family decision with required input roles and a rejected remote execution flag, unblocking later preview compile planning only.
- mock_debt_gate: fixture-only/local-preview debt remains; the classifier cannot retire VASP input compilation, final input approval, POTCAR selection, runner, remote, parser, artifact-store, evidence-ledger, or claim debt.
- mainline_eligibility: eligible because it supplies the missing upstream gate for `capability.vasp.input_preview_compile` and shortens the ResearchDecisionPackage -> TaskGraph -> VASP preview path without adding another receipt-only field.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion beyond fixture-local evidence; do not mark final input readiness or scientific usability.

Completion standard:

- `chem_compute_vasp.task_families` exposes `VaspTaskFamilyIntakeRequest`, `VaspTaskFamilyDecision`, `VaspTaskFamily`, `classify_vasp_task_family`, `QualificationBoundaryError`, and `ForbiddenSideEffectError`.
- The classifier returns a decision object with `task_family`, `candidate_families`, `required_inputs`, `unsupported_reasons`, `rejected_remote_execution`, `qualification_ceiling`, and forbidden-output boundaries.
- Supported fixture text selects adsorption, defect, NEB, AIMD, relaxation, or static-style families without compiling inputs, writing files, submitting jobs, or creating claims.
- Ambiguous or unsupported text returns a blocked/local decision instead of raising final-input, runner, remote-submit, claim, or capability-promotion semantics.
- Current Chem Compute abstractions and official/OSS/legacy references are checked before implementation; reuse decisions are recorded without adding dependencies.

Verification:

- RED/GREEN VASP task-family test asserts adsorption fixture classification, required inputs, rejected remote execution, qualification ceiling, and absence of forbidden outputs.
- RED/GREEN test asserts ambiguous multi-family text remains local/review-required and does not compile or submit.
- RED/GREEN test asserts declared enum fields reject unknown values.
- `uv run pytest packages/chem_compute_vasp/tests/test_task_family_intake.py -q`
- `uv run pytest packages/chem_compute_vasp -q`
- `B:\Chem_Compute\.venv-main\Scripts\ruff.exe check packages\chem_compute_vasp\src\chem_compute_vasp\task_families.py packages\chem_compute_vasp\tests\test_task_family_intake.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the slice imports forbidden network/remote/runner libraries, adds a dependency, writes files outside the declared fixture, compiles INCAR/KPOINTS/POSCAR/POTCAR, selects POTCAR, mutates ledgers from production code, creates a TaskGraph, dispatches a runner, performs real compute, releases a claim, creates scientific conclusions, or promotes capability/final success.

### TASK-0079 Add VASP input preview compile receipt

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\IMPLEMENTATION_QUEUE.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\03_CAPABILITY_REGISTRY_INITIAL.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-VASP-002-input-preview-compile.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\09_CODEX_SLICE_PROMPTS\PROMPT-SLICE-VASP-002.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\05_LEGACY_CODE_ANCHOR_MAP.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\06_OSS_REFERENCE_MANIFEST.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`

Implementation Evidence Check:

- capability_id: `capability.vasp.input_preview_compile`
- design_queue_task_id: `TASK-012-vasp-002`
- repo_task_id: `TASK-0079`
- slice_id: `SLICE-VASP-002`
- slice_card: `08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md`
- acceptance_matrix_entry_found: true; required command is `uv run pytest packages/chem_compute_vasp/tests/test_input_preview_compile.py -q`
- slice_card_function_signature_found: true for `compile_vasp_input_preview(request: VaspInputPreviewRequest) -> VaspInputPreviewReceipt`
- model_field_spec_refs_checked: checked `02B_MODEL_FIELD_SPEC.yaml` for MethodDecision/ModelingDecision/ParameterDecisionSet gates, ResearchDecisionPackage/TaskGraph refs, and global no-upgrade forbidden outputs; no dedicated `VaspInputPreviewReceipt` model row is present, so this slice is constrained by the slice card, acceptance matrix, and global no-final-input/no-claim boundary.
- legacy_anchor_ids_checked: `legacy.vasp.input_compile.vasp_inputs` is present in the design anchor map and local legacy file `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\integrations\pymatgen_input_set_bridge.py` contains `build_pymatgen_input_set_plan`; use as behavior reference only, not as production dependency or copied architecture.
- oss_reference_ids_checked: `oss.pymatgen`, `oss.ase`, `oss.custodian.semantic_reference`, and official VASP Wiki input-file docs checked; no dependency is added because this slice emits Chem Compute preview DTOs and does not render final VASP inputs.
- target_files_allowed: `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- test_files_allowed: `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- fixture_files_allowed: `fixtures/vasp/adsorption_minimal_request.json`
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture/local-preview only; no final success, no accepted claim, no scientific conclusion.

Task readiness note:

- task_execution_status: `completed_after_fixture_validation`
- dependency_gate: pass for fixture-local use of `capability.vasp.task_family_intake`, `capability.research.decision_package_to_taskgraph`, and `capability.core.authorization_ticket` refs; fail for treating any upstream as final-input approval, POTCAR selection, runner authorization enforcement, artifact/provenance store authority, evidence-ledger authority, claim release, scientific acceptance, or capability promotion.
- closure_gate: before = ResearchDecisionPackage/TaskGraph/local readiness can reach VASP task-family intake but lacks a package-owned input preview receipt; after = `chem_compute_vasp` can emit a bounded preview receipt with planned INCAR/KPOINTS/POSCAR/POTCAR roles and blockers/next actions while preserving no filesystem run directory and no execution edge.
- mock_debt_gate: fixture-only/local-preview debt remains; this task cannot retire final input rendering, POTCAR selection, VASP executable validation, runner dispatch, remote receipt, parser replay, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it implements the next missing VASP preview capability on the current ResearchDecisionPackage -> TaskGraph -> local VASP preview path and exposes one observable package DTO instead of only adding ledger fields.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update capability maturity only to fixture/local-preview evidence if tests pass, and do not mark downstream final input readiness or scientific usability.

Completion standard:

- `chem_compute_vasp.input_compile` exposes `VaspInputPreviewRequest`, `VaspInputPreviewReceipt`, and `compile_vasp_input_preview`.
- The compiler returns planned INCAR/KPOINTS/POSCAR/POTCAR role previews using existing core input-manifest concepts and no filesystem run directory.
- The request requires task-family, ResearchDecisionPackage, TaskGraph, MethodDecision, ModelingDecision, ParameterDecisionSet, and authorization refs before preview compilation.
- The receipt carries qualification ceiling, P0 side-effect level, blockers/next actions, dry-run evidence, and forbidden-output/side-effect boundaries.
- Tests assert fixture output shape and the absence of `RunHandle`, `remote_submit_receipt`, `accepted_claim`, `scientific_conclusion`, `capability_promoted`, `final_success`, final input approval, and filesystem writes.
- Current Chem Compute abstractions and official/OSS/legacy references are checked before implementation; reuse decisions are recorded without adding dependencies.

Verification:

- RED/GREEN VASP input-preview test asserts adsorption fixture compilation produces planned INCAR/KPOINTS/POSCAR/POTCAR role previews, no run directory, P0 side-effect level, and fixture-local qualification ceiling.
- RED/GREEN test asserts missing ResearchDecisionPackage/TaskGraph/method/modeling/parameter/authorization refs block preview compilation before any final-input or execution semantics.
- RED/GREEN test asserts forbidden output fields and forbidden side effects are absent.
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_vasp\tests\test_input_preview_compile.py -q`
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_vasp -q`
- `uvx --from ruff ruff check packages\chem_compute_vasp\src\chem_compute_vasp\input_compile.py packages\chem_compute_vasp\src\chem_compute_vasp\__init__.py packages\chem_compute_vasp\tests\test_input_preview_compile.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0079 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice imports forbidden network/remote/runner libraries, adds a dependency, writes input files, creates a filesystem run directory, compiles final INCAR/KPOINTS/POSCAR/POTCAR text, selects or validates POTCAR, mutates ledgers from production code, creates TaskGraph nodes, dispatches a runner, performs real compute, releases a claim, creates scientific conclusions, or promotes capability/final success.

### TASK-0080 Bind VASP input preview receipt into campaign dry-run observability

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`

Implementation Evidence Check:

- capability_id: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`, `capability.vasp.input_preview_compile`
- repo_task_id: `TASK-0080`
- evidence_base: current HEAD before edits `691623984cc7d845dd042dc734b4826de2a71973`, startup context with current registries/design KB/code graph/Serena, code graph communities, Serena symbol overview for campaign dry-run/CLI and VASP input preview, existing TaskCenter readiness binding pattern, official VASP Wiki input-file pages, pymatgen/atomate2 official docs as non-adopted future input/workflow references, and focused RED/GREEN tests.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture/local-preview observability only; no final success, no accepted claim, no scientific conclusion.

Task readiness note:

- task_execution_status: `completed_after_fixture_validation`
- dependency_gate: pass for fixture-local consumption of externally supplied `VaspInputPreviewReceipt`-compatible objects by campaign dry-run receipt/evidence/CLI payloads; fail for campaign-side VASP input compilation, final input approval, POTCAR selection, runner authorization, artifact/provenance store authority, evidence-ledger authority, claim release, scientific acceptance, or capability promotion.
- closure_gate: before = `capability.vasp.input_preview_compile` produced a package-owned preview receipt but campaign dry-run evidence and CLI observability could not carry it; after = campaign can carry and expose the supplied preview receipt through receipt, evidence metadata, and CLI payload while preserving dry-run boundaries.
- mock_debt_gate: fixture-only/local-preview debt remains; this task cannot retire final input rendering, POTCAR selection, VASP executable validation, runner dispatch, remote receipt, parser replay closure, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it connects the VASP preview receipt from `TASK-0079` into the existing ResearchDecisionPackage/TaskGraph-to-campaign observable path, reducing closed-loop distance more than another isolated VASP DTO field.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only candidate/fixture observability evidence and do not mark downstream final input readiness or scientific usability.

Completion standard:

- `CampaignDryRunSpec` and `CampaignDryRunReceipt` accept an optional externally supplied `vasp_input_preview`.
- Campaign dry-run evidence metadata contains a whitelisted `vasp_input_preview` subset with preview IDs, upstream refs, input roles, blockers/next actions, and no-write/no-final-input boundary fields.
- `build_campaign_dry_run_cli_payload(..., vasp_input_preview=...)` serializes the supplied preview receipt at top level and mirrors the whitelisted evidence metadata.
- Campaign does not import VASP preview compilation logic into orchestration, generate VASP inputs, write files, create run directories, select POTCAR, dispatch runners, mutate stores, release claims, or promote capability.

Verification:

- RED tests first failed with missing `vasp_input_preview` parameters on `CampaignDryRunSpec` and `build_campaign_dry_run_cli_payload`.
- GREEN tests assert a fixture-built `VaspInputPreviewReceipt` is carried in receipt/evidence metadata and CLI payload without `run_handle`, `run_directory`, or `workdir` preview metadata.
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py::test_campaign_dry_run_binds_vasp_input_preview_metadata packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py::test_campaign_cli_payload_serializes_supplied_vasp_input_preview -q`
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_campaign -q`
- `uv run --no-sync --with pytest python -m pytest packages\chem_compute_vasp\tests\test_input_preview_compile.py -q`
- `uvx --from ruff ruff check packages\chem_compute_campaign\src\chem_compute_campaign\dry_run.py packages\chem_compute_campaign\src\chem_compute_campaign\cli_dry_run.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0080 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, lets campaign compile VASP inputs, renders final INCAR/KPOINTS/POSCAR/POTCAR text, writes files, creates run directories, selects POTCAR, mutates ledgers from production code, creates TaskGraph nodes, dispatches a runner, performs real compute, releases a claim, creates scientific conclusions, or promotes capability/final success.

### TASK-0081 Bridge ResearchDecisionPackage TaskGraph objects to VASP input preview

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/vasp_preview_bridge.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/task_families.py`

Implementation Evidence Check:

- capability_id: `capability.campaign.vasp_preview_bridge`, `capability.vasp.input_preview_compile`, `capability.research.decision_package_to_taskgraph`
- repo_task_id: `TASK-0081`
- evidence_base: current HEAD before edits `a753f5cf3a8c4665b3d016a5945ce1ec9736c4bc`, startup context with current registries/design KB/code graph/Serena, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/VASP preview gates, code graph campaign/VASP communities, Serena symbol overview for research decision, VASP input preview, and VASP task-family APIs, official VASP Wiki input-file pages, pymatgen official VASP I/O docs and MIT license evidence, atomate2 VASP workflow docs as non-adopted future workflow reference, and focused RED/GREEN tests.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/vasp_preview_bridge.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/__init__.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_vasp_preview_bridge.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture/local-preview bridge only; no final success, no accepted claim, no scientific conclusion.

Task readiness note:

- task_execution_status: `completed_after_fixture_validation`
- dependency_gate: pass for fixture-local use of `capability.research.decision_package_to_taskgraph`, `capability.vasp.task_family_intake`, and `capability.vasp.input_preview_compile`; fail for treating the bridge as final input approval, POTCAR selection, dispatch approval, persistent state truth, artifact/evidence store authority, claim release, scientific acceptance, or capability promotion.
- closure_gate: before = VASP preview compilation required string refs or externally supplied receipts, leaving the C2 `ResearchDecisionPackageModel`/`CampaignSpecModel`/`WorkflowGraph` object chain outside preview request construction; after = campaign can validate those real in-memory objects and compile a VASP preview receipt through the existing VASP compiler while preserving P0 fixture-only boundaries.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter resolution, final VASP input rendering, POTCAR selection, VASP executable validation, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it replaces string-only/manual preview request construction with object-bound C2-to-VASP preview request validation on the current ResearchDecisionPackage -> TaskGraph -> VASP preview path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only fixture-local bridge maturity and do not mark downstream final input readiness or scientific usability.

Completion standard:

- `chem_compute_campaign.vasp_preview_bridge` exposes `VaspPreviewBridgeRequest` and `compile_vasp_preview_from_research_decision`.
- The bridge consumes `ResearchDecisionPackageModel`, `CampaignSpecModel`, core `WorkflowGraph`, `MethodModelingParameterDecisionModel`, and `VaspTaskFamilyDecision` objects and validates matching package/spec/graph/method/modeling/parameter/domain-node refs.
- The bridge builds the existing `VaspInputPreviewRequest` and calls `compile_vasp_input_preview` without rendering final VASP input text, selecting POTCAR, writing files, creating run directories, dispatching runners, mutating stores, releasing claims, or promoting capability.
- Tests assert successful object-bound receipt compilation plus rejection of task-graph mismatch, unapproved ResearchDecisionPackage, and method-ref mismatch.

Verification:

- RED test first failed with `ModuleNotFoundError: No module named 'chem_compute_campaign.vasp_preview_bridge'`.
- GREEN tests assert C2 object-bound preview receipt compilation and boundary rejection cases.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py -q` with `PYTHONPATH` including `work\pytest-target` and package `src` dirs
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign -q` with the same local pytest fallback
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests\test_input_preview_compile.py packages\chem_compute_vasp\tests\test_task_family_intake.py -q` with the same local pytest fallback
- `uvx --from ruff ruff check packages\chem_compute_campaign\src\chem_compute_campaign\vasp_preview_bridge.py packages\chem_compute_campaign\src\chem_compute_campaign\__init__.py packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0081 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, renders final INCAR/KPOINTS/POSCAR/POTCAR text, writes files, creates run directories, selects POTCAR, mutates ledgers from production code, creates new TaskGraph nodes, dispatches a runner, performs real compute, releases a claim, creates scientific conclusions, or promotes capability/final success.

### TASK-0082 Gate ResearchDecisionPackage VASP preview bridge with TaskCenter readiness

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_ops/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/vasp_preview_bridge.py`
- `packages/chem_compute_ops/src/chem_compute_ops/task_center.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`

Implementation Evidence Check:

- capability_id: `capability.campaign.vasp_preview_bridge`, `capability.ops.taskcenter_admission_gate`, `capability.vasp.input_preview_compile`, `capability.research.decision_package_to_taskgraph`
- repo_task_id: `TASK-0082`
- evidence_base: current HEAD before edits `20a19fd7d312925000375118452224c29a0dfcbd`, startup context with current registries/design KB/code graph/Serena, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/TaskCenter/authorization/artifact/provenance/evidence, code graph campaign/VASP/remote communities, Serena symbol overview for VASP bridge, TaskCenter readiness, and VASP preview APIs, and official/OSS workflow reference search for Pydantic/jobflow/AiiDA/Temporal.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/vasp_preview_bridge.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/__init__.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_vasp_preview_bridge.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture/local-preview bridge only; no final success, no accepted claim, no scientific conclusion.

Task readiness note:

- task_execution_status: `completed_after_fixture_validation`
- dependency_gate: pass for fixture-local use of `capability.research.decision_package_to_taskgraph`, `capability.ops.taskcenter_admission_gate`, `capability.vasp.task_family_intake`, and `capability.vasp.input_preview_compile`; fail for treating readiness as persistent StateCenter/TaskCenter truth, dispatch approval, final input readiness, POTCAR selection, artifact/evidence store authority, claim release, scientific acceptance, or capability promotion.
- closure_gate: before = the VASP preview bridge validated C2 objects but accepted raw authorization refs without requiring the already-built local execution-readiness package; after = a readiness-gated bridge path validates matching ResearchDecisionPackage, CampaignSpec, TaskGraph, task node, authorization, and no-dispatch boundaries before compiling the existing VASP preview receipt.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter resolution, final VASP input rendering, POTCAR selection, VASP executable validation, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it connects the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview path and removes one manual/string-ref gate on the current critical path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only fixture-local bridge maturity/limitations and do not mark downstream final input readiness or scientific usability.

Completion standard:

- `chem_compute_campaign.vasp_preview_bridge` exposes a readiness-gated bridge request/helper that consumes the existing `VaspPreviewBridgeRequest` plus a local TaskCenter readiness object.
- The helper validates matching ResearchDecisionPackage, CampaignSpec, TaskGraph, task node, and authorization refs before calling the existing `compile_vasp_preview_from_research_decision`.
- The helper rejects blocked readiness packages and mismatched task graph or authorization refs.
- The helper does not import ops into campaign production code, duplicate TaskCenter admission logic, render final VASP input text, select POTCAR, write files, create run directories, dispatch runners, mutate stores, release claims, or promote capability.

Verification:

- RED test must first fail for the missing readiness-gated bridge API.
- GREEN focused bridge tests assert successful readiness-gated preview compilation plus rejection of blocked readiness and authorization/ref mismatch.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py -q` with local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign -q` with the same local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_ops\tests\test_task_center_admission.py packages\chem_compute_vasp\tests\test_input_preview_compile.py packages\chem_compute_vasp\tests\test_task_family_intake.py -q` with the same local pytest fallback/PYTHONPATH if needed.
- `uvx --from ruff ruff check packages\chem_compute_campaign\src\chem_compute_campaign\vasp_preview_bridge.py packages\chem_compute_campaign\src\chem_compute_campaign\__init__.py packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0082 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, imports ops production code into campaign, duplicates TaskCenter admission logic, renders final INCAR/KPOINTS/POSCAR/POTCAR text, writes files, creates run directories, selects POTCAR, mutates ledgers from production code, creates new TaskGraph nodes, dispatches a runner, performs real compute, releases a claim, creates scientific conclusions, or promotes capability/final success.

### TASK-0083 Bind readiness-gated VASP preview into campaign dry-run receipts

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/vasp_preview_bridge.py`

Implementation Evidence Check:

- capability_id: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`, `capability.campaign.vasp_preview_bridge`, `capability.ops.taskcenter_admission_gate`, `capability.vasp.input_preview_compile`
- repo_task_id: `TASK-0083`
- evidence_base: current HEAD before edits `c97f686b361fa1227196747b98187c4aab63193c`, startup context with clean git status, current registries/design KB/code graph/Serena freshness, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/TaskCenter/readiness/VASP preview/dry-run observability, internal reuse search for `task_center_readiness`, `vasp_input_preview`, and `compile_vasp_preview_from_task_center_readiness`, and official/OSS reference search for Pydantic/AiiDA workflow patterns.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_vasp_preview_bridge.py`, `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture/local dry-run observability only; no final success, no accepted claim, no scientific conclusion.

Task readiness note:

- task_execution_status: `completed_after_fixture_validation`
- dependency_gate: pass for fixture-local consumption of an externally supplied `VaspPreviewReadinessGateRequest` and existing campaign dry-run/CLI metadata binding; fail for creating TaskCenter admission in campaign, persistent StateCenter/TaskCenter truth, authorization enforcement, dispatch approval, final input readiness, POTCAR selection, artifact/evidence store authority, claim release, scientific acceptance, or capability promotion.
- closure_gate: before = readiness-gated VASP preview compilation exists but a campaign dry-run caller must manually compile and pass a separate preview receipt; after = the dry-run receipt path can consume the readiness-gated bridge object, compile the existing preview receipt through the existing bridge, and expose readiness plus preview metadata together.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter resolution, final VASP input rendering, POTCAR selection, VASP executable validation, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it removes one manual bridge step on the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> dry-run evidence/CLI observable path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only fixture-local dry-run observability limitations and do not mark downstream final input readiness or scientific usability.

Completion standard:

- `CampaignDryRunSpec` can carry an already-built readiness-gated VASP preview request and `orchestrate_campaign_dry_run` resolves it through `compile_vasp_preview_from_task_center_readiness`.
- The resolved dry-run receipt and evidence metadata expose both the TaskCenter readiness object and the VASP input preview receipt without requiring the caller to separately pass a precompiled preview receipt.
- `build_campaign_dry_run_cli_payload` can consume the same readiness-gated preview request and serialize both `task_center_readiness` and `vasp_input_preview` in the existing CLI payload shape.
- The implementation rejects ambiguous or mismatched supplied readiness/preview inputs rather than bypassing the readiness gate.
- The implementation does not import ops production code into campaign, duplicate TaskCenter admission logic, create TaskCenter admissions, render final VASP input text, select POTCAR, write files, create run directories, dispatch runners, mutate stores, release claims, perform real compute, or promote capability.

Verification:

- RED tests must first fail because `CampaignDryRunSpec` / `build_campaign_dry_run_cli_payload` do not accept a readiness-gated VASP preview request.
- GREEN focused bridge/dry-run tests assert readiness-gated preview compilation into receipt/evidence metadata and CLI payload serialization.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py -q` with local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` with the same local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign -q` with the same local pytest fallback/PYTHONPATH if needed.
- `uvx --from ruff ruff check packages\chem_compute_campaign\src\chem_compute_campaign\dry_run.py packages\chem_compute_campaign\src\chem_compute_campaign\cli_dry_run.py packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0083 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, imports ops production code into campaign, duplicates TaskCenter admission logic, creates TaskCenter admission records, renders final INCAR/KPOINTS/POSCAR/POTCAR text, writes files, creates run directories, selects POTCAR, mutates ledgers from production code, creates new TaskGraph nodes, dispatches a runner, performs real compute, releases a claim, creates scientific conclusions, or promotes capability/final success.

### TASK-0084 Add no-op runner admission preview receipt

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/src/chem_compute_core/noop_runner.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`

Implementation Evidence Check:

- capability_id: `capability.runner.local_noop_authorized_run`, `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- repo_task_id: `TASK-0084`
- evidence_base: current HEAD before edits `f3eb22441ddf97225a69ae347e888b3fe1774975`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/TaskCenter/VASP preview/runner admission, code graph stats and explicit changed-file impact, Serena symbol overviews for no-op runner, TaskCenter readiness, and campaign CLI dry-run, internal reuse search for `NoOpRunner.validate_authorization`, `NoOpRunner.validate_resource_budget`, and existing `runner_gates`, plus official/OSS reference search for Python dataclasses, AiiDA dry-run/provenance, and jobflow workflow concepts.
- target_files_allowed: `packages/chem_compute_core/src/chem_compute_core/noop_runner.py`, `packages/chem_compute_core/src/chem_compute_core/__init__.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_core/tests/test_noop_runner.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`, `packages/chem_compute_cli/tests/test_campaign_dry_run_cli.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture/local runner-admission preview only; no dispatch approval, no real compute, no final input readiness, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed_after_fixture_validation`
- dependency_gate: pass for reusing existing core no-op runner authorization/resource-budget gates and existing campaign/CLI dry-run payload wiring; fail for real runner adapters, SSH/SLURM dispatch, persistent authorization store, TaskCenter service mutation, artifact/provenance/evidence store authority, final input readiness, scientific acceptance, or capability promotion.
- closure_gate: before = campaign dry-run exposed runner gates only after the no-op run path and had no distinct admission-preview object; after = core emits a pre-submit admission preview receipt, no-op execution records that preview, failed admission stops before handle creation, and the campaign/CLI observable path exposes `runner_admission`.
- mock_debt_gate: no real runner admission, remote scheduler validation, persistent TaskCenter/StateCenter truth, artifact/provenance/evidence persistence, final input rendering, or accepted-claim debt is retired.
- mainline_eligibility: eligible because it adds the next explicit runner-admission boundary after the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> dry-run observable path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only fixture-local runner-admission observability limitations.

Completion standard:

- Core exposes `NoOpRunnerAdmissionPreview` and `preview_no_op_runner_admission`.
- The preview aggregates existing no-op authorization and resource-budget gates, preserves command/runner/plugin/authorization refs, and explicitly reports `dispatch_permitted=false`, `external_compute=false`, and `runner_submit_performed=false`.
- `execute_authorized_no_op_run` includes the preview in `NoOpRunReceipt` and refuses to create a handle when preview blockers exist.
- Campaign/CLI dry-run payloads expose `runner_admission` without removing the existing `runner_gates` compatibility payload.
- The slice does not add dependencies, real runner adapters, SSH/SLURM actions, persistent state/store writes, final VASP inputs, artifact promotion, evidence-ledger writes, claim release, scientific conclusions, or capability promotion.

Verification:

- RED focused tests first fail because `preview_no_op_runner_admission` is missing.
- GREEN focused tests cover admission preview no-submit behavior, failed-admission no-handle behavior, and campaign CLI `runner_admission` payload serialization.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_noop_runner.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py::test_campaign_cli_payload_wires_lit_run_evidence_claim_and_projection -q` with local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_noop_runner.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` with the same local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign -q` with the same local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_contracts.py packages\chem_compute_core\tests\test_noop_runner.py -q` with the same local pytest fallback/PYTHONPATH if needed.
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0084 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, treats admission preview as dispatch approval, adds real runner adapters, performs SSH/SLURM or external compute, writes final inputs, creates run directories, mutates persistent state/stores, writes artifact/provenance/evidence ledgers from production code, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0085 Add local execution evidence package preview

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_core/src/chem_compute_core/artifact_provenance.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`

Implementation Evidence Check:

- capability_id: `capability.core.artifact_provenance_receipt`, `capability.knowledge.evidence_and_claim_basics`, `capability.ops.taskcenter_admission_gate`, `capability.vasp.input_preview_compile`, `capability.runner.local_noop_authorized_run`, `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- repo_task_id: `TASK-0085`
- evidence_base: current HEAD before edits `017817da4dccc2fdf6eceb9ce58a906c4e20ad0a`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/runner admission/artifact provenance/evidence package/VASP preview, code graph search for `DryRunEvidencePacket`, Serena references for `build_dry_run_evidence_packet` and `CampaignDryRunReceipt`, internal reuse search for existing `DryRunEvidencePacket`, campaign `EvidenceRecord`, run artifact/provenance payloads, and no-op admission preview, plus official/OSS reference checks for W3C PROV, AiiDA provenance concepts, and RO-Crate packageable research object concepts.
- target_files_allowed: `packages/chem_compute_core/src/chem_compute_core/artifact_provenance.py`, `packages/chem_compute_core/src/chem_compute_core/__init__.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_core/tests/test_artifact_provenance_dry_run.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: local dry-run execution evidence package preview only; no persistent artifact/provenance/evidence store, no dispatch approval, no final input readiness, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of existing `DryRunEvidencePacket`, `ArtifactReceipt`, `ProvenanceEvent`, `EvidenceRecord`, TaskCenter readiness metadata, VASP input-preview metadata, parser replay refs, and no-op runner admission preview; fail for persistent artifact/provenance/evidence stores, real runner adapters, SSH/SLURM dispatch, final input readiness, scientific acceptance, or capability promotion.
- closure_gate: before = dry-run campaign evidence exposes run artifacts/provenance, readiness, VASP preview, parser replay, and runner admission as separate receipt fields; after = one local evidence package preview binds those refs and limitations into an inspectable no-write package on the dry-run path.
- mock_debt_gate: fixture/local dry-run debt remains; this task cannot retire persistent StateCenter/TaskCenter truth, real authorization enforcement/store, artifact/provenance/evidence persistence, final input rendering, real runner admission/dispatch, or accepted-claim debt.
- mainline_eligibility: eligible because it reduces the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> runner admission -> evidence package distance without adding a store or promoting dry-run evidence.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only fixture-local evidence-package observability limitations.

Completion standard:

- Core `DryRunEvidencePacket` can carry local context refs and metadata for readiness, preview, runner admission, parser replay, and boundary flags without changing existing callers.
- Campaign dry-run receipts build a `local_evidence_package` from the existing no-op run artifact/provenance events and evidence record, preserving dry-run claim eligibility.
- CLI dry-run payloads serialize `local_evidence_package` with packet/evidence/artifact/provenance refs, context refs, boundary flags, limitations, and no forbidden output fields.
- The slice does not add dependencies, real runner adapters, SSH/SLURM actions, persistent store writes, final VASP inputs, artifact promotion, evidence-ledger writes, claim release, scientific conclusions, or capability promotion.

Verification:

- RED focused tests first fail because `build_dry_run_evidence_packet` does not accept context refs and campaign payloads do not expose `local_evidence_package`.
- GREEN focused tests cover core local evidence package context metadata and campaign CLI payload serialization.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_artifact_provenance_dry_run.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py::test_campaign_cli_payload_wires_lit_run_evidence_claim_and_projection -q` with local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_core\tests\test_artifact_provenance_dry_run.py -q` with the same local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign -q` with the same local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_artifact_provenance_dry_run.py packages\chem_compute_core\tests\test_artifact_provenance_receipt.py -q` with the same local pytest fallback/PYTHONPATH if needed.
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0085 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, treats local evidence package preview as persisted evidence-ledger truth, writes artifacts/provenance/evidence stores, treats runner admission as dispatch approval, adds real runner adapters, performs SSH/SLURM or external compute, writes final inputs, creates run directories, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0086 Add VASP input text compile preview

- `AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.vasp.input_preview_compile`
- repo_task_id: `TASK-0086`
- evidence_base: current HEAD before edits `6a649b3b1b62f112250fc3f597e0992915d59ba9`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for ResearchDecisionPackage/TaskGraph/VASP input preview text roles, code-review-graph minimal context, Serena symbol checks for `VaspInputPreviewReceipt` and `compile_vasp_input_preview`, internal reuse check for existing `MaterializedInputFile` role previews and fixture payload, plus Firecrawl official/OSS searches for VASP input-file docs, pymatgen VASP I/O, and ASE VASP calculator references.
- target_files_allowed: `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`, `packages/chem_compute_vasp/src/chem_compute_vasp/__init__.py`
- test_files_allowed: `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- fixture_files_allowed: `fixtures/vasp/adsorption_minimal_request.json`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write VASP input text preview only; no final input approval, no POTCAR content, no run directory, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of the existing `VaspInputPreviewRequest`, `VaspInputPreviewReceipt`, `MaterializedInputFile`, and adsorption fixture; fail for adding pymatgen/ASE as dependencies without full version/license evidence, selecting or rendering POTCAR, final input approval, filesystem materialization, runner admission/dispatch, artifact/provenance/evidence persistence, accepted scientific validation, or real compute.
- closure_gate: before = `capability.vasp.input_preview_compile` emits planned INCAR/KPOINTS/POSCAR/POTCAR role previews but no input text; after = the receipt includes auditable fixture-local text previews for INCAR, KPOINTS, and POSCAR while POTCAR remains a selection-required blocker with no content.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter object resolution, production VASP input rendering, POTCAR policy, filesystem materialization, VASP executable validation, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> dry-run/evidence observable path by making the VASP preview inspectable beyond file-role metadata without crossing into final input readiness.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only fixture-local preview content and limitations.

Completion standard:

- `VaspInputPreviewReceipt` carries a deterministic no-write `compiled_input_previews` list for INCAR, KPOINTS, POSCAR, and POTCAR.
- INCAR/KPOINTS/POSCAR previews include stable, auditable text derived from request refs and fixture-level defaults, clearly marked as preview-only.
- POTCAR preview has no rendered content and records `selection_required` plus a blocker/limitation for pseudopotential policy.
- Existing `input_role_previews` behavior remains compatible for downstream campaign/dry-run consumers.
- Tests assert forbidden outputs/side effects remain absent and no run directory, file write, final input approval, dispatch, store write, claim release, scientific conclusion, or capability promotion is emitted.

Verification:

- RED focused test first fails because `VaspInputPreviewReceipt` does not expose compiled text previews.
- GREEN focused VASP input-preview tests cover text preview shape, POTCAR selection blocker, role preview compatibility, and boundary flags.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests\test_input_preview_compile.py -q` with local pytest fallback/PYTHONPATH if needed.
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0086 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, selects or renders POTCAR, treats preview text as final VASP input, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0087 Bind VASP preview receipt into no-write materialized input bundle preview

- `AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/plugin.py`
- `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.vasp.input_preview_compile`
- repo_task_id: `TASK-0087`
- evidence_base: current HEAD before edits `0721a24c2933fd559468db5ab694f8a057ac1f15`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for VASP input preview/materialized input bundle/no-write boundary, code-review-graph architecture and flow list, Serena symbol overviews for `input_compile.py`, `plugin.py`, and core contracts, internal reuse checks for `MaterializedInputBundle`/`MaterializedInputFile` and VASP dry-run renderer, plus Firecrawl official/OSS searches for VASP input-file docs, pymatgen VASP I/O, and ASE VASP calculator references.
- target_files_allowed: `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`, `packages/chem_compute_vasp/src/chem_compute_vasp/__init__.py`
- test_files_allowed: `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write VASP input bundle preview only; no final input approval, no POTCAR selection/content, no run directory, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of the existing `VaspInputPreviewReceipt`, `VaspInputTextPreview`, `MaterializedInputFile`, `MaterializedInputBundle`, and adsorption fixture; fail for adding pymatgen/ASE as dependencies without full version/license evidence, selecting or rendering POTCAR, final input approval, filesystem materialization, runner admission/dispatch, artifact/provenance/evidence persistence, accepted scientific validation, or real compute.
- closure_gate: before = the current VASP preview receipt carries no-write text previews but is not bound back into the core input bundle contract; after = a pure helper returns a `MaterializedInputBundle` preview whose manifest mirrors the receipt roles, whose command preview carries receipt/ResearchDecisionPackage/TaskGraph boundary refs, and whose workdir is caller-supplied preview metadata only.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter object resolution, production VASP input rendering, POTCAR policy, filesystem materialization, VASP executable validation, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle -> dry-run/evidence observable path without crossing into final input readiness.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only fixture-local no-write materialized input bundle preview behavior and limitations.

Completion standard:

- Existing `VaspInputPreviewReceipt` objects can be converted to `MaterializedInputBundle` previews without writing or creating a directory.
- The resulting bundle uses the preview receipt ID/request as local preview metadata, mirrors INCAR/KPOINTS/POSCAR/POTCAR role manifest entries, keeps all manifest entries `would_write=false`, and keeps POTCAR `selection_required`.
- The command preview exposes the receipt/request/ResearchDecisionPackage/TaskGraph/authorization boundary and explicitly blocks final input approval, POTCAR rendering, and runner dispatch.
- Tests assert forbidden outputs/side effects remain absent and no run directory, file write, final input approval, dispatch, store write, claim release, scientific conclusion, or capability promotion is emitted.

Verification:

- RED focused test first fails because no helper exists to build a `MaterializedInputBundle` from `VaspInputPreviewReceipt`.
- GREEN focused VASP input-preview tests cover no-write bundle shape, manifest mirroring, command preview boundary refs, nonexistent preview workdir preservation, and forbidden-output absence.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests\test_input_preview_compile.py -q` with local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests -q`
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0087 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, selects or renders POTCAR, treats the bundle preview as final VASP input materialization, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0088 Bind VASP preview bundle into campaign dry-run observability

- `AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`
- `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.campaign.dry_run_orchestration`, `capability.vasp.input_preview_compile`
- repo_task_id: `TASK-0088`
- evidence_base: current HEAD before edits `6fca130215c51ccb404fb508292b20c2e5ca5baf`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for VASP preview bundle/campaign dry-run/local evidence boundaries, code-review-graph architecture and flow list, Serena symbol overviews for campaign dry-run/CLI and VASP input compile APIs, internal reuse checks for existing `vasp_input_preview`, `local_evidence_package`, `MaterializedInputBundle`, `NoOpRunner` command authorization, plus official VASP input-file docs and pymatgen/ASE VASP I/O references.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write VASP preview bundle observability only; no final input approval, no POTCAR selection/content, no run directory, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of `VaspInputPreviewReceipt`, `build_vasp_preview_materialized_input_bundle`, existing campaign optional VASP preview binding, existing CLI payload serializers, and local evidence package context metadata; fail for replacing runner-owned `input_bundle`, adding dependencies, selecting/rendering POTCAR, final input approval, filesystem materialization, runner admission/dispatch, artifact/provenance/evidence persistence, accepted scientific validation, or real compute.
- closure_gate: before = campaign dry-run can carry a VASP preview receipt, but the preview-built `MaterializedInputBundle` from `TASK-0087` is not visible in receipt/evidence/CLI/local evidence context; after = campaign dry-run exposes an optional `vasp_input_bundle_preview` derived from an existing or readiness-gated VASP preview while preserving the existing runner input bundle.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter object resolution, production VASP input rendering, POTCAR policy, filesystem materialization, VASP executable validation, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> dry-run/evidence observable path without crossing into final input readiness or runner authority.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only no-write dry-run observability.
- completion_result: `TASK-0088` added optional `vasp_input_bundle_preview` to campaign dry-run receipt/evidence/local-evidence/CLI observability, kept runner-owned `input_bundle` unchanged, and passed focused/affected campaign plus VASP package validation before final closeout.

Completion standard:

- When a campaign dry-run receipt contains a VASP input preview receipt, it also carries a no-write `vasp_input_bundle_preview` derived through the VASP-owned helper.
- The existing `input_bundle` used by the no-op runner remains the engine-rendered runner bundle and is not replaced by the VASP preview bundle.
- Evidence metadata and local evidence package context metadata include a bounded preview-bundle summary with task ID, preview workdir string, command preview, role manifest metadata, artifact count, and no-write/final-input boundary flags.
- CLI dry-run payloads expose top-level `vasp_input_bundle_preview` without preview text, POTCAR content, final input approval, or filesystem materialization.

Verification:

- RED focused campaign dry-run test first fails because `CampaignDryRunReceipt` does not expose `vasp_input_bundle_preview`.
- RED CLI payload test first fails because `build_campaign_dry_run_cli_payload(..., vasp_input_preview=...)` does not serialize `vasp_input_bundle_preview`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` with local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests -q`
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0088 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice replaces the runner-owned `input_bundle`, widens no-op runner authorization, adds a dependency, selects or renders POTCAR, treats the preview bundle as final VASP input materialization, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0089 Add VASP input materialization readiness gate

- `AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/__init__.py`
- `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.vasp.input_preview_compile`
- repo_task_id: `TASK-0089`
- evidence_base: current HEAD before edits `47e0ac7a2945b3c1ed50c34959b3d8bfe6fc123f`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for ResearchDecisionPackage/TaskGraph/TaskCenter/VASP final input/POTCAR/materialization boundaries, code-review-graph architecture and flow list, Serena activation/memories, internal reuse checks for existing `VaspInputPreviewReceipt`, `MaterializedInputBundle`, `build_vasp_preview_materialized_input_bundle`, and VASP preview role metadata, plus official VASP input-file docs and pymatgen/ASE VASP I/O references.
- target_files_allowed: `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`, `packages/chem_compute_vasp/src/chem_compute_vasp/__init__.py`
- test_files_allowed: `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write materialization readiness only; no final input approval, no POTCAR selection/content, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of `VaspInputPreviewReceipt`, `MaterializedInputBundle`, `MaterializedInputFile`, `build_vasp_preview_materialized_input_bundle`, existing VASP input role metadata, and adsorption fixture; fail for adding dependencies, selecting/rendering POTCAR, approving final inputs, filesystem materialization, runner admission/dispatch, artifact/provenance/evidence persistence, accepted scientific validation, or real compute.
- closure_gate: before = the no-write preview bundle is inspectable, but there is no machine-readable VASP-owned gate explaining why it is not yet materializable as final VASP input; after = VASP exposes a pure readiness receipt/gate that lists required approvals, POTCAR policy, path/materialization preconditions, blockers, next actions, forbidden side effects, and boundary flags before any write-capable final input compiler can exist.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter object resolution, production VASP input rendering, POTCAR policy implementation, filesystem materialization, VASP executable validation, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> final input materialization path by making the next blockers explicit without crossing into writes or runner authority.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only no-write readiness gating.
- completion_result: `TASK-0089` added `VaspInputMaterializationReadiness` and `evaluate_vasp_input_materialization_readiness`, exported the API, kept materialization blocked, rejected write-capable manifests, and passed focused/affected VASP plus campaign dry-run validation before final closeout.

Completion standard:

- VASP exposes a pure readiness helper for an existing no-write `MaterializedInputBundle` preview.
- The readiness payload states `materialization_permitted=false`, `filesystem_materialized=false`, `final_input_approved=false`, and `potcar_content_rendered=false`.
- The readiness payload includes blockers for final input approval and POTCAR policy/content selection, plus next actions that route to an authorized final input compiler only after required approvals.
- The helper rejects preview bundles whose file manifest would write, preserving no-write boundaries.
- No directories or files are created and no runner/remote/store side effects occur.

Verification:

- RED focused VASP test first fails because the readiness helper/export does not exist.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests\test_input_preview_compile.py -q` with local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0089 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, selects or renders POTCAR, treats readiness as final VASP input approval, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0090 Add VASP input materialization authorization preview

- `AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/__init__.py`
- `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.vasp.input_preview_compile`
- repo_task_id: `TASK-0090`
- evidence_base: current HEAD before edits `7d757b04350bc1825ca12fcdab298f2d80d4af00`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical queries for ResearchDecisionPackage/TaskGraph/TaskCenter/VASP final input/POTCAR/materialization/authorization boundaries, code-review-graph architecture overview with metadata lag noted, Serena activation plus symbol checks, internal reuse checks for `VaspInputMaterializationReadiness`, `MaterializedInputBundle`, `ComputeAuthorization`, `GateResult`, and no-op runner admission previews, plus official VASP input/POTCAR docs and pymatgen/ASE VASP input-writing references.
- target_files_allowed: `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`, `packages/chem_compute_vasp/src/chem_compute_vasp/__init__.py`
- test_files_allowed: `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write authorization preview only; no final input approval, no POTCAR selection/content, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of existing `VaspInputMaterializationReadiness`, core `ComputeAuthorization`, `GateResult`, `GateStatus`, `Severity`, existing no-op runner command-authorization semantics, VASP preview bundle metadata, and adsorption fixture; fail for adding dependencies, selecting/rendering POTCAR, approving final inputs, filesystem materialization, runner admission/dispatch, artifact/provenance/evidence persistence, accepted scientific validation, or real compute.
- closure_gate: before = VASP readiness reports final-input/POTCAR/filesystem blockers but does not connect them to a core authorization object or required command scope; after = VASP exposes a pure authorization preview that breaks out final-input, POTCAR, and filesystem authorization gates and records whether a future materialization command is currently authorized, while keeping materialization blocked.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter object resolution, production VASP input rendering, POTCAR policy implementation, filesystem materialization, VASP executable validation, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization boundary path without crossing into writes or runner authority.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only no-write materialization authorization preview gating.
- completion_result: `TASK-0090` added `VaspInputMaterializationAuthorizationPreview` and `preview_vasp_input_materialization_authorization`, exported the API, kept materialization blocked, exposed final-input/POTCAR/filesystem authorization gates, checked the `vasp.input.materialize` command scope, and passed focused/affected VASP plus campaign dry-run validation before final closeout.

Completion standard:

- VASP exposes a pure authorization preview helper for an existing `VaspInputMaterializationReadiness` plus core `ComputeAuthorization`.
- The preview includes `GateResult` objects for final input approval, POTCAR policy/content, and filesystem materialization authorization.
- The filesystem authorization gate checks a required materialization command scope in `ComputeAuthorization.allowed_commands` and expiration, but does not perform or permit materialization.
- The preview keeps `materialization_permitted=false`, `filesystem_materialized=false`, `final_input_approved=false`, `potcar_content_rendered=false`, and `runner_dispatch_permitted=false`.
- The helper rejects readiness objects that would already permit materialization and never creates directories, writes files, renders POTCAR, dispatches runners, mutates stores, or promotes capability.

Verification:

- RED focused VASP test first fails because the authorization preview helper/export does not exist.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests\test_input_preview_compile.py -q` with local pytest fallback/PYTHONPATH if needed.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_vasp\tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0090 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, selects or renders POTCAR, treats authorization preview as final VASP input approval, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0091 Expose VASP materialization authorization preview in campaign dry-run observability

- `AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`
- `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.campaign.dry_run_orchestration`
- repo_task_id: `TASK-0091`
- evidence_base: current HEAD before edits `77aae00daa4b9e88981ef8d2f8470f88663f8c24`, clean startup context after local UV cache/TMP override, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for ResearchDecisionPackage/TaskGraph/VASP materialization authorization/final-input/POTCAR/filesystem boundaries, code-review-graph architecture overview and suggested bridge-node questions, Serena activation plus symbol checks for campaign dry-run/CLI and VASP materialization authorization APIs, internal reuse checks for `VaspInputMaterializationAuthorizationPreview`, `VaspInputMaterializationReadiness`, `MaterializedInputBundle`, `EvidenceRecord.metadata`, `DryRunEvidencePacket.context_metadata`, and existing campaign VASP preview/bundle metadata serializers, plus official VASP input-file docs and pymatgen/ASE/custodian VASP input-writing references from Firecrawl.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write observability only; no final input approval, no POTCAR selection/content, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of existing campaign dry-run receipt/evidence/local-evidence/CLI payload paths plus existing VASP materialization authorization preview DTOs; fail for final input generation, POTCAR selection/rendering, filesystem materialization, runner admission/dispatch, persistent TaskCenter/StateCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate: before = VASP materialization authorization preview exists only at the VASP package boundary and is not visible on the current campaign dry-run/evidence/CLI observable path; after = campaign can carry an externally supplied VASP materialization authorization preview into receipt, evidence metadata, local evidence context refs/metadata, and CLI JSON while keeping it preview-only and blocked.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter object resolution, production VASP input rendering, POTCAR policy implementation, filesystem materialization, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> campaign dry-run/evidence/CLI observable path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only optional no-write materialization authorization observability.
- completion_result: `TASK-0091` added optional `vasp_materialization_authorization_preview` binding to campaign dry-run spec/receipt, evidence metadata, local evidence context, and CLI payloads; tests prove final-input/POTCAR gates remain blocked, filesystem authorization is inspectable, and no workdir/files are created.

Completion standard:

- Campaign dry-run accepts an externally supplied `VaspInputMaterializationAuthorizationPreview`-compatible object without creating it internally.
- Campaign receipt carries the preview separately from the runner-owned `input_bundle` and existing `vasp_input_bundle_preview`.
- Evidence metadata and local evidence context metadata expose a bounded JSON-safe subset containing preview IDs, authorization ID, required command, required inputs, file manifest, gate payloads, blockers, next actions, and no-write/no-final-input/no-POTCAR/no-dispatch boundary flags.
- CLI payload exposes the same bounded metadata under `vasp_materialization_authorization_preview`.
- The slice never creates directories, writes files, renders or selects POTCAR, approves final inputs, dispatches runners, mutates stores, performs real compute, releases claims, or promotes capability.

Verification:

- RED focused campaign/CLI tests first fail because `CampaignDryRunSpec` and `build_campaign_dry_run_cli_payload` do not accept `vasp_materialization_authorization_preview`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py::test_campaign_dry_run_binds_vasp_materialization_authorization_preview packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py::test_campaign_cli_payload_serializes_vasp_materialization_authorization_preview -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_vasp\tests\test_input_preview_compile.py -q`
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0091 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, creates or mutates TaskCenter admission, selects or renders POTCAR, treats materialization authorization preview as final VASP input approval, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0092 Derive VASP materialization authorization preview inside campaign dry-run

- `AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`
- `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.campaign.dry_run_orchestration`
- repo_task_id: `TASK-0092`
- evidence_base: current HEAD before edits `f8db43194d84878f15424a9c427cad0af120427c`, clean startup context, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for ResearchDecisionPackage/TaskGraph/TaskCenter/VASP materialization authorization/final-input/POTCAR/filesystem/runner boundaries, code-review-graph architecture overview with metadata lag noted but no indexed-file changes, Serena activation plus symbol checks for campaign dry-run/CLI, VASP preview bridge, VASP materialization readiness/authorization helpers, and ops readiness models, internal reuse checks for `build_vasp_preview_materialized_input_bundle`, `evaluate_vasp_input_materialization_readiness`, `preview_vasp_input_materialization_authorization`, `VaspInputMaterializationAuthorizationPreview`, `ComputeAuthorization`, `EvidenceRecord.metadata`, and `DryRunEvidencePacket.context_metadata`, plus official VASP input docs and pymatgen/ASE/custodian VASP input-writing references checked during this session.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write derivation and observability only; no final input approval, no POTCAR selection/content, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of existing readiness-gated VASP preview bridge, preview-to-bundle helper, VASP materialization readiness helper, materialization authorization preview helper, core `ComputeAuthorization`, and campaign dry-run evidence/local-evidence/CLI serializers; fail for final input generation, POTCAR selection/rendering, filesystem materialization, runner admission/dispatch, persistent TaskCenter/StateCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate: before = campaign can expose only an externally supplied materialization authorization preview, so callers must manually stitch VASP preview -> bundle -> readiness -> authorization preview outside the dry-run path; after = campaign can derive the same no-write authorization preview when supplied an existing or readiness-gated VASP preview plus materialization `ComputeAuthorization`, then expose it through the existing receipt/evidence/local-evidence/CLI path.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent StateCenter/TaskCenter object resolution, production VASP input rendering, POTCAR policy implementation, filesystem materialization, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> campaign dry-run/evidence/CLI observable path by moving the VASP-owned no-write derivation into campaign dry-run orchestration.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only optional no-write derivation/observability within campaign dry-run.
- completion_result: `TASK-0092` added optional `vasp_materialization_authorization` binding to campaign dry-run and CLI helper, derives a no-write materialization authorization preview through existing VASP helpers when a VASP preview/bundle path is present, rejects ambiguous supplied-and-derived inputs, rejects derivation without a VASP preview path, exposes the bounded preview through existing evidence/local-evidence/CLI metadata, and keeps final-input/POTCAR/materialization/runner gates blocked.

Completion standard:

- Campaign dry-run accepts a supplied materialization `ComputeAuthorization` and derives a `VaspInputMaterializationAuthorizationPreview` from the resolved VASP input preview/bundle path.
- Campaign rejects ambiguous input when both an already-built materialization authorization preview and a materialization authorization object are supplied.
- Campaign receipt, evidence metadata, local evidence context metadata, and CLI payload expose the same bounded authorization-preview metadata already used by `TASK-0091`.
- The derived preview remains separate from the runner-owned `input_bundle`, never uses the no-op runner authorization as materialization authorization, and preserves blocked final-input/POTCAR gates.
- The slice never creates directories, writes files, renders or selects POTCAR, approves final inputs, dispatches runners, mutates stores, performs real compute, releases claims, or promotes capability.

Verification:

- RED focused campaign/CLI tests first fail because campaign dry-run cannot derive `vasp_materialization_authorization_preview` from `vasp_materialization_authorization`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py::test_campaign_dry_run_derives_vasp_materialization_authorization_preview packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py::test_campaign_cli_payload_derives_vasp_materialization_authorization_preview -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_vasp\tests\test_input_preview_compile.py -q`
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0092 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, creates or mutates TaskCenter admission, selects or renders POTCAR, treats materialization authorization preview as final VASP input approval, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0093 Add VASP final input materialization preflight package

- `AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-VASP-002-input-preview-compile.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/__init__.py`
- `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.vasp.input_preview_compile`
- repo_task_id: `TASK-0093`
- evidence_base: current HEAD before edits `c315e32591d55ef834bdf5c2aee29da2b79a8cd3`, clean startup context, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical queries for ResearchDecisionPackage/TaskGraph/VASP final input/POTCAR/materialization authorization boundaries, code-review-graph status and no-change detection with metadata lag noted, startup-reported Serena fresh state, internal reuse checks for `build_vasp_preview_materialized_input_bundle`, `evaluate_vasp_input_materialization_readiness`, `preview_vasp_input_materialization_authorization`, `VaspInputMaterializationReadiness`, `VaspInputMaterializationAuthorizationPreview`, `ComputeAuthorization`, and `GateResult`, plus official VASP input/POTCAR docs and pymatgen/ASE/custodian VASP input-writing references checked during this session.
- target_files_allowed: `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`, `packages/chem_compute_vasp/src/chem_compute_vasp/__init__.py`
- test_files_allowed: `packages/chem_compute_vasp/tests/test_input_preview_compile.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write preflight package only; no final input approval, no POTCAR selection/content, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of existing VASP preview receipt, no-write preview-bundle helper, materialization readiness helper, materialization authorization preview helper, core `ComputeAuthorization`, and core `GateResult`; fail for final VASP input rendering, POTCAR selection/rendering, filesystem materialization, runner admission/dispatch, persistent StateCenter/TaskCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate: before = callers can inspect preview bundle, readiness, and materialization authorization preview only as separate objects; after = VASP exposes one preflight package that binds those objects and gate results into a final-input/materialization preflight handoff for future compiler work while keeping the path blocked.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent object resolution, production VASP input rendering, POTCAR policy implementation, filesystem materialization, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> final-input compiler preflight handoff path without adding receipt-only fields.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only a no-write VASP final-input/materialization preflight package.

Completion standard:

- `chem_compute_vasp` exposes a pure `VaspFinalInputMaterializationPreflight` package and builder that consumes an existing `VaspInputPreviewReceipt`, target preview workdir, and materialization `ComputeAuthorization`.
- The builder reuses existing VASP helpers to create the no-write `MaterializedInputBundle` preview, materialization readiness, and materialization authorization preview, then binds them with consistent task/workdir/required-input refs and gate results.
- The preflight package reports final-input and POTCAR gates as blocked, reports filesystem command authorization separately, and keeps materialization/final-input compiler permissions false.
- The package never creates directories, writes files, renders or selects POTCAR, approves final inputs, dispatches runners, mutates stores, performs real compute, releases claims, or promotes capability.

Verification:

- RED focused VASP test first fails because `VaspFinalInputMaterializationPreflight` and `build_vasp_final_input_materialization_preflight` do not exist.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_vasp\tests\test_input_preview_compile.py::test_vasp_final_input_materialization_preflight_packages_preview_chain -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_vasp\tests\test_input_preview_compile.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_vasp -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0093 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, creates or mutates TaskCenter admission, selects or renders POTCAR, treats preflight as final VASP input approval, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0094 Bind VASP final input materialization preflight into campaign dry-run observability

- `AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-VASP-002-input-preview-compile.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`
- `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`
- `fixtures/vasp/adsorption_minimal_request.json`

Implementation Evidence Check:

- capability_id: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- repo_task_id: `TASK-0094`
- evidence_base: current HEAD before edits `ac75565aedbe6d0a3b08859f6796fc5b21268fc4`, clean startup context, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB coverage at 224 documents and 18 capabilities, code graph content check with metadata lag but no indexed-file changes, startup-reported Serena fresh state, internal reuse checks for `build_vasp_final_input_materialization_preflight`, existing campaign dry-run evidence/local-evidence/CLI metadata serializers, `ComputeAuthorization`, `MaterializedInputBundle`, and VASP preview chain, plus official VASP input/POTCAR docs and pymatgen/ASE/custodian VASP input-writing references checked during this session.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write campaign observability only; no final input approval, no POTCAR selection/content, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of existing campaign dry-run receipt/evidence/local-evidence/CLI payload paths, the VASP final-input/materialization preflight builder, existing VASP preview receipt/bundle/readiness/authorization-preview chain, and core `ComputeAuthorization`; fail for final VASP input rendering, POTCAR selection/rendering, filesystem materialization, runner admission/dispatch, persistent StateCenter/TaskCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate: before = campaign dry-run could derive and expose the materialization authorization preview, while the VASP final-input/materialization preflight package stayed outside dry-run/evidence/CLI observability; after = campaign dry-run derives the preflight package from the same resolved preview and authorization, exposes it through receipt/evidence/local evidence/CLI metadata, and keeps the nested authorization preview visible.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent object resolution, production VASP input rendering, POTCAR policy implementation, filesystem materialization, runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> final-input/materialization preflight -> campaign dry-run/evidence/CLI observable path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only no-write campaign dry-run observability for the VASP final-input/materialization preflight package.

Completion standard:

- Campaign dry-run derives `VaspFinalInputMaterializationPreflight` through `build_vasp_final_input_materialization_preflight` when `vasp_materialization_authorization` and a resolved VASP preview are supplied.
- The receipt exposes `vasp_final_input_materialization_preflight` and continues exposing `vasp_materialization_authorization_preview` from the nested preflight.
- Evidence metadata, local evidence package context metadata, and CLI payloads include a bounded JSON-safe `vasp_final_input_materialization_preflight` summary with gate payloads, file manifest, and nested authorization-preview summary.
- Ambiguous supplied authorization-preview plus supplied materialization authorization remains rejected, and a VASP preview remains required before derivation.
- The path never creates directories, writes files, renders or selects POTCAR, approves final inputs, dispatches runners, mutates stores, performs real compute, releases claims, or promotes capability.

Verification:

- RED focused campaign tests first failed because `CampaignDryRunReceipt.vasp_final_input_materialization_preflight` and CLI top-level `vasp_final_input_materialization_preflight` did not exist.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py::test_campaign_dry_run_derives_vasp_final_input_materialization_preflight -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py::test_campaign_cli_payload_derives_vasp_final_input_materialization_preflight -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_vasp\tests\test_input_preview_compile.py -q`
- `uvx --from ruff ruff check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0094 --include-git-status --json`
- `git diff --check`

Risk gate:

- Stop if the slice adds a dependency, creates or mutates TaskCenter admission, selects or renders POTCAR, treats preflight as final VASP input approval, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0095 Gate VASP final input preflight against runner admission in campaign dry-run

- `AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`
- `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`

Implementation Evidence Check:

- capability_id: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- repo_task_id: `TASK-0095`
- evidence_base: current HEAD before edits `aa59dfeaba7b3c4d6894c95e18178263af1fe859`, clean startup context, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/final input preflight/runner admission/evidence package, code graph minimal context with content checked and metadata lag noted, Serena fresh state, internal reuse checks for `VaspFinalInputMaterializationPreflight`, `NoOpRunnerAdmissionPreview`, `GateResult`, campaign dry-run evidence/local-evidence/CLI serializers, plus Firecrawl GitHub search for AiiDA workflow/provenance references.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`, `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`, `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write consistency gate only; no final input approval, no POTCAR selection/content, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for fixture-local reuse of existing campaign dry-run receipt/evidence/local-evidence/CLI payload paths, VASP final-input/materialization preflight metadata, core no-op runner admission preview, and core `GateResult`; fail for real runner adapters, final VASP input rendering, POTCAR selection/rendering, filesystem materialization, persistent TaskCenter/StateCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate: before = campaign dry-run exposed VASP final-input/materialization preflight and no-op runner admission as separate metadata paths, so mismatched task refs could appear side by side without a single evidence-visible gate; after = campaign dry-run emits a `GateResult`-shaped preflight-to-runner consistency gate into evidence metadata, local evidence context, and CLI payloads.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent object resolution, production VASP input rendering, POTCAR policy implementation, filesystem materialization, real runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> final-input/materialization preflight -> runner admission -> evidence/CLI observable path by making preflight/runner task mismatch explicit.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only no-write campaign dry-run consistency observability.

Completion standard:

- Campaign dry-run creates an evidence-visible VASP preflight/runner admission gate whenever a VASP final-input/materialization preflight is present.
- A mismatched preflight task and runner admission task yields a blocked gate with bounded task IDs, refs, blocker reason, no-dispatch/no-materialization flags, and forbidden outputs.
- Evidence metadata, local evidence package context metadata, and CLI payloads include the same JSON-safe gate summary.
- The path never creates directories, writes files, renders or selects POTCAR, approves final inputs, dispatches runners, mutates stores, performs real compute, releases claims, or promotes capability.

Verification:

- RED focused campaign test first failed because `EvidenceRecord.metadata["vasp_preflight_runner_admission_gate"]` did not exist.
- RED CLI test first failed because top-level `vasp_preflight_runner_admission_gate` did not exist.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py::test_campaign_dry_run_blocks_preflight_runner_task_mismatch -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py::test_campaign_cli_payload_derives_vasp_final_input_materialization_preflight -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`

Risk gate:

- Stop if the slice adds a dependency, creates or mutates TaskCenter admission, selects or renders POTCAR, treats the gate as final VASP input approval or dispatch approval, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0096 Align readiness-gated VASP preview task ref with TaskGraph node

- `AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `packages/chem_compute_vasp/AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/vasp_preview_bridge.py`
- `packages/chem_compute_campaign/tests/test_vasp_preview_bridge.py`

Implementation Evidence Check:

- capability_id: `capability.campaign.vasp_preview_bridge`, `capability.campaign.dry_run_orchestration`
- repo_task_id: `TASK-0096`
- evidence_base: current HEAD before edits `29ca53aff12182da3f9b9084b901417763417c8b`, clean fast-start context, current task/capability registries by targeted line lookup, code graph campaign/VASP communities, Serena symbol overview for the VASP preview bridge tests, internal reuse checks for `VaspPreviewReadinessGateRequest`, `_domain_task_graph_node_id`, `compile_vasp_preview_from_research_decision`, VASP preview receipts, campaign dry-run preflight metadata, and no-op runner admission preview.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/vasp_preview_bridge.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_vasp_preview_bridge.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: fixture-local/no-write task-ref alignment only; no final input approval, no POTCAR selection/content, no filesystem materialization, no runner dispatch, no store write, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for internal reuse of the existing campaign-owned VASP preview bridge, domain TaskGraph node binding helper, readiness validation, VASP preview compiler, campaign dry-run orchestration, and no-op runner admission preview; fail for new workflow engines, new TaskCenter logic, VASP final input rendering, POTCAR selection/rendering, filesystem materialization, real runners, persistent stores, accepted scientific validation, real compute, or dependency adoption.
- closure_gate: before = readiness-gated VASP preview compilation validated the TaskGraph node but still used the bridge request ID as the VASP preview/preflight task ref, so a campaign dry-run using the validated domain task could hit the preflight/runner mismatch gate; after = readiness-gated preview compilation uses the validated domain TaskGraph node ID as the preview/preflight task ref, allowing the downstream preflight/runner admission consistency gate to pass when the campaign task is aligned.
- mock_debt_gate: fixture/local-preview debt remains; this task cannot retire persistent object resolution, production VASP input rendering, POTCAR policy implementation, filesystem materialization, real runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> final-input/materialization preflight -> runner admission -> evidence path by aligning the task reference used across the bridge and dry-run admission.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only readiness-gated VASP preview task-ref alignment.

Completion standard:

- Readiness-gated VASP preview compilation uses the validated domain TaskGraph node ID as the preview receipt request ID.
- Campaign dry-run with a readiness-gated VASP preview and materialization preflight produces a passing preflight-to-runner admission gate when the `CalculationTask.task_id` matches the domain TaskGraph node.
- The path never creates directories, writes files, renders or selects POTCAR, approves final inputs, dispatches runners, mutates stores, performs real compute, releases claims, or promotes capability.

Verification:

- RED focused bridge test first failed because the readiness-gated preview request ID remained `vasp-input-preview.adsorption.bridge` instead of `domain_task_plan`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py::test_readiness_gated_vasp_preview_bridge_compiles_from_admitted_readiness -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py::test_campaign_dry_run_readiness_gated_preflight_matches_runner_admission -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_campaign\src\chem_compute_campaign\vasp_preview_bridge.py packages\chem_compute_campaign\tests\test_vasp_preview_bridge.py`

Risk gate:

- Stop if the slice adds a dependency, creates or mutates TaskCenter admission, changes direct non-readiness bridge semantics, selects or renders POTCAR, treats task-ref alignment as final VASP input approval or dispatch approval, writes files, creates run directories, performs SSH/SLURM or external compute, dispatches runners, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0097 Build ComputeAuthorization from authorization ticket

- `AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_core/src/chem_compute_core/authorization.py`
- `packages/chem_compute_core/src/chem_compute_core/__init__.py`
- `packages/chem_compute_core/tests/test_authorization_ticket.py`

Implementation Evidence Check:

- capability_id: `capability.core.authorization_ticket`, `capability.runner.local_noop_authorized_run`
- repo_task_id: `TASK-0097`
- evidence_base: current HEAD before edits `f4100ccbbfddb101d0b15bdabbb11496fdf3249d`, clean fast-start context, current task/capability registry targeted lookups, internal reuse checks for `AuthorizationTicketModel`, `AuthorizationTicketIssueRequest`, `ComputeAuthorization`, and no-op runner authorization consumers.
- target_files_allowed: `packages/chem_compute_core/src/chem_compute_core/authorization.py`, `packages/chem_compute_core/src/chem_compute_core/__init__.py`
- test_files_allowed: `packages/chem_compute_core/tests/test_authorization_ticket.py`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: pure local DTO bridge only; no approval workflow, authorization store, TaskCenter mutation, runner handle, remote submit, final input, accepted claim, or scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for internal reuse of existing authorization ticket models and core `ComputeAuthorization`; fail for policy engines, persistent authorization stores, TaskCenter services, real runner adapters, remote schedulers, artifact/provenance stores, real compute, or dependency adoption.
- closure_gate: before = ticket issuance and no-op/preflight execution authorization were separate DTO paths that required hand-built `ComputeAuthorization`; after = core exposes a pure bridge that turns an issued ticket into `ComputeAuthorization` while preserving ticket command scope, runner profiles, resource limits, expiry, and stop conditions.
- mock_debt_gate: fixture/local DTO debt remains; this task cannot retire persistent approval ownership, authorization storage, TaskCenter state integration, production runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> authorization ticket -> no-op runner/preflight authorization path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only pure authorization-ticket-to-compute-authorization bridge.

Completion standard:

- Core exposes a pure function that accepts an issued authorization ticket and returns a `ComputeAuthorization`.
- The bridge preserves ticket ID, expiry, allowed commands, runner profile refs, stop conditions, and bounded resource limits.
- The path does not create approval decisions, persist authorization state, issue runner handles, submit remote work, write stores, release claims, or promote capability.

Verification:

- RED focused test first failed because `build_compute_authorization_from_ticket` was not exported by `chem_compute_core.authorization`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_authorization_ticket.py::test_authorization_ticket_builds_compute_authorization -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_authorization_ticket.py packages\chem_compute_core\tests\test_noop_runner.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_core\src\chem_compute_core\authorization.py packages\chem_compute_core\src\chem_compute_core\__init__.py packages\chem_compute_core\tests\test_authorization_ticket.py`

Risk gate:

- Stop if the slice adds a dependency, broadens command scope beyond the ticket, fabricates plugin or runner authority, creates persistent authorization state, creates or mutates TaskCenter admission, dispatches runners, performs SSH/SLURM or external compute, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0099 Admit no-op runner directly from authorization ticket

- `AGENTS.md`
- `packages/chem_compute_core/AGENTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_core/src/chem_compute_core/noop_runner.py`
- `packages/chem_compute_core/src/chem_compute_core/__init__.py`
- `packages/chem_compute_core/tests/test_noop_runner.py`

Implementation Evidence Check:

- capability_id: `capability.runner.local_noop_authorized_run`, `capability.core.authorization_ticket`
- repo_task_id: `TASK-0099`
- evidence_base: dirty startup context with parallel MCP files left unowned, current task/capability targeted lookups, code graph impact check for core authorization/no-op runner files, Serena project activation, internal reuse checks for `build_compute_authorization_from_ticket`, `AuthorizationTicketModel`, `NoOpRunner`, `preview_no_op_runner_admission`, and `execute_authorized_no_op_run`.
- target_files_allowed: `packages/chem_compute_core/src/chem_compute_core/noop_runner.py`, `packages/chem_compute_core/src/chem_compute_core/__init__.py`
- test_files_allowed: `packages/chem_compute_core/tests/test_noop_runner.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `COMPONENT_REGISTRY.md`, `INTERFACE_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: local ticket-backed no-op runner admission and no-op receipt only; no approval workflow, authorization store, TaskCenter mutation, remote submit, real compute, final input, accepted claim, or scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for internal reuse of existing ticket-to-compute-authorization bridge and existing no-op runner gates; fail for policy engines, persistent authorization stores, TaskCenter services, real runner adapters, remote schedulers, artifact/provenance stores, real compute, or dependency adoption.
- closure_gate: before = callers had to manually convert issued tickets into `ComputeAuthorization` before local no-op runner admission; after = core exposes ticket-backed preview and no-op execution helpers that route issued tickets through the existing bridge and runner gates.
- mock_debt_gate: fixture/local runner debt remains; this task cannot retire persistent approval ownership, authorization storage, TaskCenter state integration, production runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the ResearchDecisionPackage -> TaskGraph -> authorization ticket -> local runner admission evidence path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only local no-op runner helper surface and tests.

Completion standard:

- Core no-op runner exposes helpers that accept an issued authorization ticket for admission preview and no-op execution.
- The helpers reuse `build_compute_authorization_from_ticket` and then delegate to existing `preview_no_op_runner_admission` / `execute_authorized_no_op_run`.
- Package exports expose the new helpers alongside existing no-op runner helpers.
- The path does not create approval decisions, persist authorization state, mutate TaskCenter, submit remote work, write stores, release claims, or promote capability.

Verification:

- RED focused test first failed because ticket-backed no-op runner helpers were missing from `chem_compute_core.noop_runner`.
- RED export test first failed because package-level exports were missing.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_noop_runner.py::test_authorization_ticket_can_preview_and_execute_noop_runner_admission -q`
- `$env:PYTHONPATH = 'D:\SYSTEM\Desktop\chem_compute_codex_workspace\packages\chem_compute_core\src'; B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_noop_runner.py::test_authorization_ticket_noop_runner_helpers_are_exported_from_core_package -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_authorization_ticket.py packages\chem_compute_core\tests\test_noop_runner.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_core\src\chem_compute_core\noop_runner.py packages\chem_compute_core\src\chem_compute_core\__init__.py packages\chem_compute_core\tests\test_noop_runner.py`

Risk gate:

- Stop if the slice adds a dependency, broadens command scope beyond the ticket, fabricates plugin or runner authority, creates persistent authorization state, creates or mutates TaskCenter admission, dispatches runners beyond the existing local no-op receipt, performs SSH/SLURM or external compute, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0100 Admit campaign dry-run from authorization ticket

- `AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`

Implementation Evidence Check:

- capability_id: `capability.campaign.dry_run_orchestration`, `capability.runner.local_noop_authorized_run`, `capability.core.authorization_ticket`
- repo_task_id: `TASK-0100`
- evidence_base: dirty startup context with parallel MCP files left unowned, targeted dry-run/authorization searches, code graph impact check for campaign dry-run, Serena project activation, internal reuse checks for `CampaignDryRunSpec`, `orchestrate_campaign_dry_run`, `AuthorizationTicketModel`, and `execute_authorized_no_op_run_from_ticket`.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_dry_run_orchestration.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `COMPONENT_REGISTRY.md`, `INTERFACE_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: local campaign dry-run no-op admission only; no approval workflow, authorization store, TaskCenter mutation, remote submit, real compute, final input, accepted claim, or scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for internal reuse of the core ticket-backed no-op runner helper and existing campaign dry-run orchestration; fail for policy engines, persistent authorization stores, TaskCenter services, real runner adapters, remote schedulers, artifact/provenance stores, real compute, or dependency adoption.
- closure_gate: before = campaign dry-run callers had to provide a hand-built `ComputeAuthorization`; after = campaign dry-run can consume an issued authorization ticket directly through existing core runner gates while preserving the old authorization-object path.
- mock_debt_gate: fixture/local dry-run debt remains; this task cannot retire persistent approval ownership, authorization storage, TaskCenter state integration, production runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the ResearchDecisionPackage -> TaskGraph -> authorization ticket -> campaign dry-run -> local runner admission evidence path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only campaign dry-run ticket-backed admission wiring and tests.

Completion standard:

- Campaign dry-run spec accepts an issued runner authorization ticket plus explicit operator and purpose.
- Orchestration accepts either a supplied `ComputeAuthorization` or a spec ticket, rejects both, and rejects neither.
- Ticket-backed orchestration delegates to the core ticket-backed no-op runner helper.
- Existing authorization-object callers continue to pass.
- The path does not create approval decisions, persist authorization state, mutate TaskCenter, submit remote work, write stores, release claims, or promote capability.

Verification:

- RED focused test first failed because `CampaignDryRunSpec` did not accept `runner_authorization_ticket`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py::test_campaign_dry_run_admits_noop_runner_from_authorization_ticket -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_campaign\src\chem_compute_campaign\dry_run.py packages\chem_compute_campaign\tests\test_dry_run_orchestration.py`

Risk gate:

- Stop if the slice adds a dependency, broadens command scope beyond the ticket, fabricates plugin or runner authority, creates persistent authorization state, creates or mutates TaskCenter admission, dispatches runners beyond the existing local no-op receipt, performs SSH/SLURM or external compute, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0098 Add structure source provider catalog MCP dry-run

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`
- `tools/mcp/README.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\02_结构准备与结构转换子程序.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\06_结构对象_转换回执_拓扑审查字段规范.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\09_结构准备_结构转换完整任务链.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\00_VASP子程序总设计.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\01_VASP任务族与任务入口.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\02_VASP结构准备_输入编译.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\05_VASP完整任务链_节点输出与Owner映射.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\IMPLEMENTATION_QUEUE.yaml`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\02B_MODEL_FIELD_SPEC.yaml`
- legacy references: `cas_md_automation/src/cas_md_automation/builders/fetchers/provider_index.py`, `cas_md_automation/src/cas_md_automation/builders/fetchers/providers.py`, `cas_md_automation/src/cas_md_automation/builders/fetchers/fetcher.py`
- `tools/mcp/servers/structure.py`
- `packages/chem_compute_core/tests/test_project_mcp_servers.py`

Implementation Evidence Check:

- capability_id: `capability.structure.source_provider_catalog_mcp`, `capability.lit.source_route_and_quality`
- repo_task_id: `TASK-0098`
- evidence_base: dirty startup context with unrelated no-op runner and authorization edits classified as not-owned, design-tree structure/VASP source-chain docs, source registry provider candidates, official provider/API documentation searches, legacy OPTIMADE-first fetcher files inspected as behavior reference only, and focused RED/GREEN MCP tests.
- target_files_allowed: `tools/mcp/servers/structure.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_servers.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `SOURCE_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `LEGACY_REUSE_LEDGER.md`, `COMPONENT_REGISTRY.md`, `INTERFACE_REGISTRY.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: MCP source metadata and fixture replay only; no live provider retrieval, canonical structure object, conversion receipt, engine preflight pass, final input approval, real compute, accepted claim, or scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for developer-tool use of existing source registry candidates, existing MCP protocol/server framework, and fixture-level source-quality boundary; fail for live provider retrieval, persistent source stores, canonical structure contracts, conversion receipt persistence, engine handoff, real compute, or claim evidence.
- closure_gate: before = `chem-structure` exposed structure manipulation/preflight helpers but no governed provider catalog or source-record dry-run surface; after = MCP can return governed provider metadata and fixture-backed source records with hashes and source-quality ceilings, reducing the source-chain gap before canonicalization tasks.
- mock_debt_gate: dry-run/fixture debt remains; this task declares no live API calls and cannot retire canonicalization, conversion receipt, lineage, structure quality gates, final engine input, or real provider ingestion debt.
- mainline_eligibility: eligible as an MCP/front-door source-chain slice because it prevents source-free structures from being treated as engine-ready and exposes missing-secret or fixture-replay status in machine-readable form.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add developer-tool source-provider catalog and source-record dry-run/replay only.

Completion standard:

- `chem-structure` exposes a provider catalog covering Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB.
- Provider rows include provider ID, capabilities, official/source URL basis, license note, auth scheme, and secret environment variable names only.
- Source-record resolution supports dry-run status, missing-required-secret blocking, and fixture replay with `sha256:` raw hash and canonical-candidate ref.
- Outputs record source-quality/evidence ceiling and conversion-readiness blockers, and state that provider responses cannot replace `ResearchDecisionPackage`, `CanonicalStructure`, `ConversionReceipt`, structure gates, final inputs, or claim evidence.

Verification:

- RED focused tests first failed because `structure_provider_catalog` and `structure_resolve_source_record` did not exist.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_servers.py::test_structure_provider_catalog_exposes_registered_source_boundaries packages\chem_compute_core\tests\test_project_mcp_servers.py::test_structure_source_record_blocks_missing_required_token packages\chem_compute_core\tests\test_project_mcp_servers.py::test_structure_source_record_fixture_replay_emits_hash_and_canonical_ref -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_servers.py::test_fourth_wave_mcp_servers_list_expected_tools -q`
- Direct Python behavior/redaction script covering provider catalog, missing Materials Project API-key blocking, COD fixture replay hash, and JARVIS contact-email env-var redaction.
- Lightweight structure-only MCP JSON-RPC `initialize` / `tools/list` smoke covering `structure_provider_catalog` and `structure_resolve_source_record`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\servers\structure.py packages\chem_compute_core\tests\test_project_mcp_servers.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`

Risk gate:

- Stop if the slice reads or emits secret values, performs live provider network calls, adds dependencies, imports legacy code, writes source artifacts, creates canonical structures, writes conversion receipts as authoritative product records, approves engine handoff, changes scientific defaults, runs real compute, mutates remote state, installs Codex MCP runtime, releases claims, or promotes capability/final success.

### TASK-0102 Admit CLI campaign dry-run from authorization ticket

- `AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`

Implementation Evidence Check:

- capability_id: `capability.cli.campaign_dry_run_receipt`, `capability.campaign.dry_run_orchestration`, `capability.runner.local_noop_authorized_run`, `capability.core.authorization_ticket`
- repo_task_id: `TASK-0102`
- evidence_base: dirty startup context with parallel MCP/live-provider files left unowned, targeted CLI dry-run/authorization searches, code graph impact check for the CLI dry-run payload path, Serena project activation, internal reuse checks for `build_campaign_dry_run_cli_payload`, `CampaignDryRunSpec`, `AuthorizationTicketModel`, and `orchestrate_campaign_dry_run`, plus a narrow external authorization-framework search confirming no dependency adoption.
- target_files_allowed: `packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py`
- test_files_allowed: `packages/chem_compute_campaign/tests/test_cli_dry_run_vertical_slice.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `COMPONENT_REGISTRY.md`, `INTERFACE_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: public CLI payload construction and local campaign dry-run no-op admission only; no approval workflow, authorization store, TaskCenter mutation, remote submit, real compute, final input, accepted claim, or scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for reusing the campaign dry-run ticket path and core ticket-backed local no-op runner helper; fail for policy engines, persistent authorization stores, TaskCenter services, real runner adapters, remote schedulers, artifact/provenance stores, real compute, or dependency adoption.
- closure_gate: before = CLI dry-run payload construction still built a local `ComputeAuthorization` internally; after = callers can provide an issued runner authorization ticket directly into the CLI payload helper and see the ticket ID in runner admission and run registry evidence.
- mock_debt_gate: fixture/local dry-run debt remains; this task cannot retire persistent approval ownership, authorization storage, TaskCenter state integration, production runner dispatch, artifact-store, evidence-ledger, accepted-claim, or scientific validation debt.
- mainline_eligibility: eligible because it shortens the ResearchDecisionPackage -> TaskGraph -> authorization ticket -> campaign dry-run -> CLI payload/local runner admission evidence path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; update only CLI dry-run ticket-backed admission wiring and tests.

Completion standard:

- `build_campaign_dry_run_cli_payload` accepts an issued runner authorization ticket plus explicit operator and purpose.
- The CLI payload helper passes the ticket into `CampaignDryRunSpec` and does not also construct a local `ComputeAuthorization`.
- The resulting payload exposes the ticket ID through existing runner admission and run registry evidence fields.
- Existing CLI dry-run payload tests continue to pass.
- The path does not create approval decisions, persist authorization state, mutate TaskCenter, submit remote work, write stores, release claims, or promote capability.

Verification:

- RED focused test first failed because `build_campaign_dry_run_cli_payload` did not accept `runner_authorization_ticket`; after implementation it failed once on an incorrect direct `run.authorization_id` assertion before being corrected to the existing `run.registry_entry.authorization_id` payload path.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py::test_campaign_cli_payload_can_use_runner_authorization_ticket -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_campaign\src\chem_compute_campaign\cli_dry_run.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py`

Risk gate:

- Stop if the slice adds a dependency, broadens command scope beyond the ticket, fabricates plugin or runner authority, creates persistent authorization state, creates or mutates TaskCenter admission, dispatches runners beyond the existing local no-op receipt, performs SSH/SLURM or external compute, mutates persistent state/stores, releases claims, creates scientific conclusions, or promotes capability/final success.

### TASK-0101 Add structure source provider live metadata adapters

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/17_SECURITY_AND_SECRETS.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/SOURCE_REGISTRY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`
- `docs/adr/ADR-0013-provider-secret-source-registry.md`
- `tools/mcp/README.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\02_结构准备与结构转换子程序.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\06_结构对象_转换回执_拓扑审查字段规范.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\09_结构准备_结构转换完整任务链.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\00_VASP子程序总设计.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\01_VASP任务族与任务入口.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\02_VASP结构准备_输入编译.md`
- `tools/mcp/servers/structure.py`
- `packages/chem_compute_core/tests/test_project_mcp_structure.py`

Implementation Evidence Check:

- capability_id: `capability.structure.source_provider_catalog_mcp`
- repo_task_id: `TASK-0101`
- evidence_base: resumed dirty tree with split MCP tests complete, task objective requiring live providers, user-supplied Materials Project and NOMAD secret values stored only in user/process environment variables, source registry provider candidates, official provider/API references, legacy OPTIMADE-first fetchers retained as behavior-boundary reference only, focused MCP structure tests, direct live provider script, and structure-only JSON-RPC smoke.
- target_files_allowed: `tools/mcp/servers/structure.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_structure.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `SOURCE_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `LEGACY_REUSE_LEDGER.md`, `COMPONENT_REGISTRY.md`, `INTERFACE_REGISTRY.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: live provider metadata and bounded response hash only; no source artifact persistence, canonical structure object, conversion receipt, lineage gate, engine preflight pass, final input approval, real compute, accepted claim, or scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for developer-tool live metadata calls through existing MCP framework, existing source registry candidates, official provider endpoints/`mp-api` already available in the managed runtime, and environment-variable secret refs; fail for persistent source stores, canonical structure contracts, conversion receipt persistence, engine handoff, real compute, or claim evidence.
- closure_gate: before = provider catalog/source-record path was dry-run/fixture only; after = `chem-structure` can perform bounded live metadata retrieval for all ten registered structure/molecule providers, including required Materials Project key and optional NOMAD bearer token from environment variables only.
- mock_debt_gate: dry-run and fixture replay remain supported, but live metadata debt for the provider front door is reduced; source artifact persistence, canonicalization, conversion receipt, lineage, structure quality gate, and engine-readiness debt remain.
- mainline_eligibility: eligible as a live provider capability slice because it replaces a dry-run-only source-record edge with actual provider calls while preserving evidence ceilings and secret redaction.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no internal or production promotion; move `capability.structure.source_provider_catalog_mcp` from fixture-only evidence to integration-validated live metadata evidence.

Completion standard:

- `structure_resolve_source_record` supports `mode=live` for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB.
- Required and optional provider credentials are read only from environment variables, and serialized outputs expose no API key, token, contact-email value, raw source payload, POTCAR content, or remote state.
- Live results record `live_request` metadata, response status, bounded bytes hashed, `sha256:` raw hash, adapter ID, and `source_metadata_only` qualification boundary.
- MCP schema accepts live-mode timeout arguments, and dry-run/fixture replay behavior remains compatible with split structure MCP tests.
- Documentation and registries record live metadata status without claiming source artifact persistence, canonicalization, conversion receipts, engine preflight approval, final input approval, real compute, claim release, or capability promotion.

Verification:

- Focused structure provider tests: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_structure.py::test_structure_provider_catalog_exposes_registered_source_boundaries packages\chem_compute_core\tests\test_project_mcp_structure.py::test_structure_source_record_blocks_missing_required_token packages\chem_compute_core\tests\test_project_mcp_structure.py::test_structure_source_record_fixture_replay_emits_hash_and_canonical_ref packages\chem_compute_core\tests\test_project_mcp_structure.py::test_structure_source_record_live_mode_uses_registered_adapter_without_secret_leak packages\chem_compute_core\tests\test_project_mcp_structure.py::test_structure_provider_catalog_declares_live_provider_adapter_statuses`
- Direct Python live-provider script loaded Materials Project and NOMAD values from user environment into process environment, called all ten providers with `mode=live`, and asserted no serialized secret value leakage.
- Structure-only MCP JSON-RPC smoke initialized `--server structure`, listed tools, called `structure_provider_catalog`, and called COD live source resolution through `tools/call`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\servers\structure.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`

Risk gate:

- Stop if the slice emits secret values or raw provider payloads, treats provider metadata as claim evidence, writes source artifacts, creates canonical structures, writes conversion receipts as authoritative product records, approves engine handoff, changes scientific defaults, runs real compute, mutates remote state, installs Codex MCP runtime, releases claims, or promotes capability/final success.
### TASK-0103 Add MCP structure package handoff gate for VASP safe-submit

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\06_结构对象_转换回执_拓扑审查字段规范.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\04_共性子程序\09_结构准备_结构转换完整任务链.md`
- `tools/mcp/servers/structure.py`
- `tools/mcp/servers/vasp.py`
- `packages/chem_compute_core/tests/test_project_mcp_structure.py`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`

Implementation Evidence Check:

- capability_id: `capability.structure.source_provider_catalog_mcp`, `capability.vasp.safe_submit_mcp`
- repo_task_id: `TASK-0103`
- evidence_base: user objective requires final MCP structure-to-submit closure, current source provider live metadata is completed but explicitly lacks source artifact persistence, canonicalization, conversion receipts, lineage gates, and engine handoff; current `structure_build_slab` still writes fallback slab candidates after ASE failure; current VASP safe-submit preflight lacks structure package refs and can pass with only file/family checks.
- target_files_allowed: `tools/mcp/servers/structure.py`, `tools/mcp/servers/vasp.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_structure.py`, `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`, `packages/chem_compute_core/tests/test_project_mcp_catalog.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: bounded MCP handoff package and hard pre-submit blocker only; no product source artifact store, authoritative canonical structure persistence, final VASP input approval, POTCAR content handling, real compute, accepted claim, or scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for extending existing MCP structure source records, local POSCAR parser, MCP tool framework, VASP safe-submit preflight, and existing submit blocker tests; fail for product-level persistent canonical structure store, TaskCenter/StateCenter authority, final input materializer, or real compute.
- closure_gate: before = source provider metadata and VASP safe-submit were disconnected, slab fallback could silently create unverifiable structures, and submit preflight could pass without structure lineage/conversion refs; after = MCP emits a bounded structure preparation package and VASP safe-submit blocks structure-sensitive submissions unless source artifact, canonical object, conversion receipt, lineage, and task-family structure gate refs are present with a passing task-family structure gate.
- mock_debt_gate: local parser/fixture MCP debt remains; package refs are bounded developer-tool handoff refs, not authoritative persisted records; dry-run/fixture scope blocks promotion to production/final scientific use.
- mainline_eligibility: eligible because it reduces a concrete forbidden bypass path between structure source/canonicalization debt and VASP scheduler submission.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add integration-visible blocker evidence for MCP structure handoff readiness.

Completion standard:

- `chem-structure` exposes a structure preparation package tool or equivalent output containing `source_artifact_ref`, `canonical_object`, `conversion_receipt`, `lineage`, `task_family_structure_gate`, `required_handoff_refs`, and evidence ceiling fields.
- Slab construction no longer writes or returns a fallback slab candidate when ASE/pymatgen-style slab construction fails; the tool returns `BLOCK` or `REVIEW` with reasons and next actions.
- `submit_canonical_vasp_task` schema accepts explicit structure package refs and automatically blocks structure-sensitive task families when source artifact, canonical object, conversion receipt, lineage, or task-family structure gate refs are missing or failed.
- Existing fixture submit behavior can pass only when the new required structure refs/gate are supplied for structure-sensitive families.
- Outputs preserve no claim evidence, no final input approval, no real compute success, no raw provider payload, and no POTCAR content exposure.

Verification:

- RED/GREEN focused structure tests covering package output and fail-closed slab behavior.
- RED/GREEN focused VASP submit tests covering missing structure package blocker and passing fixture submit with required structure refs.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_structure.py::test_structure_prepare_canonical_package_links_source_receipt_lineage_and_gate packages\chem_compute_core\tests\test_project_mcp_structure.py::test_structure_build_slab_blocks_instead_of_writing_fallback packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_blocks_missing_structure_package_for_adsorption packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_writes_chdir_submission_and_provenance packages\chem_compute_core\tests\test_project_mcp_catalog.py::test_fourth_wave_mcp_servers_list_expected_tools`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_structure.py::test_structure_required_high_level_builders_run_on_fixtures`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\servers\structure.py tools\mcp\servers\vasp.py packages\chem_compute_core\tests\test_project_mcp_structure.py packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- installed `C:\Users\yangz\.codex\mcp\chem-structure-mcp.ps1` cold-start `tools/list` and `structure_prepare_canonical_package` smoke

Risk gate:

- Stop if the slice writes authoritative product source artifacts, creates persistent canonical structure records, treats MCP package refs as final input approval, weakens authorization, exposes raw provider payloads/secrets/POTCAR content, imports legacy packages, adds dependencies without approval, performs SSH/SLURM or real compute, mutates remote state, releases claims, or promotes capability/final success.
### TASK-0104 Gate VASP safe-submit on C2 decision refs or manual reproduction contract

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/servers/vasp.py`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`

Implementation Evidence Check:

- capability_id: `capability.vasp.safe_submit_mcp`
- repo_task_id: `TASK-0104`
- evidence_base: user objective requires MCP to move toward real compute-ready closure, and `docs/03_CODEX_EXECUTION_PROTOCOL.md` states paths that can generate final input or execution must either consume ResearchDecisionPackage, MethodDecision, ModelingDecision, and ParameterDecisionSet refs or be explicitly `manual_reproduction_mode`; current `submit_canonical_vasp_task` can reach submit preflight with authorization, files, DAG, family checks, and structure package refs but without those decision/manual refs.
- target_files_allowed: `tools/mcp/servers/vasp.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`, `packages/chem_compute_core/tests/test_project_mcp_catalog.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: hard pre-submit decision-source blocker only; no ResearchDecisionPackage construction, no ParameterDecisionSet construction, no final input approval, no POTCAR content handling, no real compute, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for extending the existing MCP safe-submit preflight, C2 ref naming already present in campaign design, authorization checks, and local fixture submit tests; fail for production TaskCenter/StateCenter authority, final input materializer authority, or real compute.
- closure_gate: before = authorized VASP MCP submission could proceed without C2 decision refs or explicit manual reproduction contract once other preflight checks passed; after = safe-submit blocks unless C2 refs are present or manual reproduction mode includes user parameter/source refs, a qualification ceiling, and forbidden automatic promotion.
- mock_debt_gate: refs remain developer-tool refs and are not validated against a persistent decision store; manual reproduction contract is a bounded MCP input contract, not an approval workflow.
- mainline_eligibility: eligible because it closes a direct forbidden-bypass path called out by the objective and protocol before scheduler submission.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add integration-visible submit blocker evidence.

Completion standard:

- `submit_canonical_vasp_task` schema accepts `research_decision_package_ref`, `method_decision_ref`, `modeling_decision_ref`, `parameter_decision_set_ref`, `manual_reproduction_mode`, `manual_parameter_source_ref`, `manual_user_parameter_ref`, and `manual_reproduction_qualification_ceiling`.
- Submit preflight returns a `decision_source` gate and blocks when neither complete C2 refs nor valid manual reproduction contract are supplied.
- Complete C2 refs allow existing fixture submit behavior to proceed when authorization and other preflight gates pass.
- Manual reproduction mode can proceed only when source/user parameter refs and a non-empty qualification ceiling are supplied and automatic promotion remains forbidden.
- Outputs preserve no final input approval, no real compute success, no claim evidence, and no capability promotion.

Verification:

- RED/GREEN focused VASP submit tests covering missing decision source blocker, passing C2 refs, and passing manual reproduction contract.
- RED first: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_blocks_missing_decision_source_gate packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_accepts_complete_c2_decision_refs packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_accepts_manual_reproduction_contract`
- GREEN and adjacent submit regression: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_blocks_missing_decision_source_gate packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_accepts_complete_c2_decision_refs packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_accepts_manual_reproduction_contract packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_requires_authorization_ticket packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_blocks_missing_structure_package_for_adsorption packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_writes_chdir_submission_and_provenance packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_blocks_failed_preflight packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_blocks_family_preflight_failure packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py::test_submit_canonical_vasp_task_has_family_preflight_and_resource_policy`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\servers\vasp.py packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- installed `C:\Users\yangz\.codex\mcp\chem-vasp-mcp.ps1` cold-start `tools/list` and target submit gate smoke

Risk gate:

- Stop if the slice constructs or mutates C2 decisions, treats user-supplied refs as final input approval, weakens authorization, exposes POTCAR content, adds dependencies without reuse review, imports legacy packages, performs SSH/SLURM or real compute, mutates remote state, releases claims, or promotes capability/final success.
### TASK-0105 Gate VASP safe-submit on input bundle and materialization preflight refs

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/servers/vasp.py`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`

Implementation Evidence Check:

- capability_id: `capability.vasp.safe_submit_mcp`
- repo_task_id: `TASK-0105`
- evidence_base: user objective requires MCP to become a stronger real-compute-ready chain, and design specs require VASP final input paths to pass through ResearchDecisionPackage and bounded final-input/materialization preflight before execution. Current `submit_canonical_vasp_task` can proceed with files, authorization, structure refs, and decision refs but no input-bundle/materialization preflight refs.
- target_files_allowed: `tools/mcp/servers/vasp.py`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`, `packages/chem_compute_core/tests/test_project_mcp_catalog.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- local_result_qualification_boundary: hard pre-submit input-bundle/materialization-preflight ref blocker only; no persistent ref resolution, no final input approval, no POTCAR selection/content rendering, no filesystem materialization, no SSH/SLURM, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for extending existing MCP safe-submit preflight, existing no-write VASP input bundle/materialization preflight contracts, and local fixture submit tests; fail for persistent object resolution, final input compiler approval, POTCAR policy completion, or real compute.
- closure_gate: before = authorized VASP MCP submission can proceed without any input-bundle/materialization preflight refs once file and earlier MCP gates pass; after = safe-submit blocks unless bounded input bundle/preflight refs are present and the input bundle gate status is passing.
- mock_debt_gate: refs remain developer-tool refs and are not validated against persistent stores or materialized final input bundles.
- mainline_eligibility: eligible because it blocks another direct MCP submit bypass on the real-compute path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add integration-visible submit blocker evidence.

Completion standard:

- `submit_canonical_vasp_task` and `remote_submit_canonical_vasp_task` schemas accept input-bundle/materialization-preflight refs and an input-bundle gate status.
- Submit preflight returns an `input_bundle` gate and blocks when required refs are absent or the gate status is not passing.
- Existing complete C2 and manual reproduction fixture submit paths can proceed only when the new input bundle gate is also present.
- Submit provenance records the input bundle gate.
- Outputs preserve no final input approval, no POTCAR content, no real compute success, no claim evidence, and no capability promotion.

Verification:

- RED/GREEN focused VASP submit tests covering missing input bundle gate blocker and passing input bundle gate.
- Adjacent safe-submit regression selector covering authorization, structure package, decision source, provenance, failed input preflight, family preflight failure, and resource policy.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\servers\vasp.py packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- installed `C:\Users\yangz\.codex\mcp\chem-vasp-mcp.ps1` cold-start `tools/list` and target missing-input-bundle tool-call smoke

Risk gate:

- Stop if the slice approves final input, materializes files, renders POTCAR content, weakens authorization, treats refs as persistent object truth, performs SSH/SLURM or real compute, mutates remote state, releases claims, or promotes capability/final success.
### TASK-0106 MCP forced-closure checkpoint batch for VASP/Gaussian/MD/structure boundaries

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\05_领域子程序\VASP子程序\05_VASP完整任务链_节点输出与Owner映射.md`
- `tools/mcp/servers/vasp.py`
- `tools/mcp/servers/gaussian.py`
- `tools/mcp/servers/md_analysis.py`
- `tools/mcp/servers/md_engine.py`
- `tools/mcp/servers/structure.py`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_family.py`
- `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`
- `packages/chem_compute_core/tests/test_project_mcp_md.py`
- `packages/chem_compute_core/tests/test_project_mcp_structure.py`
- `packages/chem_compute_gaussian/src/chem_compute_gaussian/toolkit.py`

Implementation Evidence Check:

- capability_id: `capability.vasp.safe_submit_mcp`, MCP Gaussian/MD/structure developer-tool boundary surfaces
- repo_task_id: `TASK-0106`
- evidence_base: user objective requires MCP to move toward real compute-ready closure in a batch rather than field-level slices. The target gap list calls out four direct bypass classes: VASP result qualification not bound to structure/input/method/evidence refs; Gaussian submit readiness not forced through canonical molecule and charge/spin readiness refs; MD analysis not bound to topology, force field, method profile, and sampling refs; and structure builders producing candidate files without builder receipts, lineage, fingerprints, or selection policy.
- target_files_allowed: `tools/mcp/servers/vasp.py`, `tools/mcp/servers/gaussian.py`, `tools/mcp/servers/md_analysis.py`, `tools/mcp/servers/md_engine.py`, `tools/mcp/servers/structure.py`, `packages/chem_compute_gaussian/src/chem_compute_gaussian/toolkit.py`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_vasp_family.py`, `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`, `packages/chem_compute_core/tests/test_project_mcp_md.py`, `packages/chem_compute_core/tests/test_project_mcp_structure.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `LEGACY_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- forced_closure_boundary: hard MCP ref/blocker/evidence-ceiling batch only; no persistent ref resolution, no final input approval, no canonical object store, no reference-state computation, no evidence packet construction, no real compute, no accepted claim, and no scientific conclusion.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for extending existing MCP schemas, current boundary payload helpers, local POSCAR/fixture parsers, existing Gaussian submit manifests, and MD analysis helpers; fail for persistent StateCenter/TaskCenter object resolution, authoritative canonical/system asset stores, evidence packet storage, claim support/release gates, or real compute.
- closure_gate: before = VASP acceptance, Gaussian submit-ready, MD analysis, and structure builder outputs could each be interpreted as stronger evidence than their required upstream refs allowed; after = each path emits blockers or non-promotable builder/readiness/evidence boundaries before downstream handoff.
- mock_debt_gate: refs remain developer-tool refs and are not validated against persistent stores; fixture outputs, parser/readiness checks, and builder receipts remain engineering evidence only and block promotion to final scientific success.
- mainline_eligibility: eligible because it closes multiple explicit MCP bypasses called out by the objective and reduces the path where local tool success can be mistaken for real scientific success.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add integration-visible forced-closure blocker and boundary evidence.

Completion standard:

- `vasp_acceptance_by_family` schema accepts result-qualification refs for structure package, input bundle, method profile, reference state, convergence gate, and evidence packet.
- Acceptance returns a `result_qualification` gate and rejects otherwise clean fixture outputs when required refs are missing or the convergence gate is not passing.
- Existing complete fixture acceptance can pass only when the result-qualification refs and passing convergence gate status are supplied.
- Gaussian submit-ready and batch manifest paths require canonical molecule and charge/spin readiness refs with a passing readiness status before dry-run/submit-ready success.
- MD analysis tools require topology, force-field, method-profile, and sampling refs before producing energy/RDF/MSD analysis payloads, and MD engine/probe outputs expose non-promotable evidence ceilings.
- Structure adsorption/interface/defect builders emit builder receipt, lineage, candidate fingerprint, selection policy, evidence ceiling, and no-promotion flags for generated candidates.
- Outputs preserve parser/postprocess/readiness/builder success as engineering evidence only and expose `can_promote_to_success=false`, `can_promote_to_claim_evidence=false`, and `publication_ready=false`.
- No real VASP/Gaussian/MD run, SSH, SLURM, remote mutation, final input approval, reference-state computation, evidence packet construction, or capability promotion is added.

Verification:

- RED/GREEN focused tests covering structure builder missing receipt/lineage/fingerprint/selection policy and passing fields.
- Focused VASP acceptance tests covering missing result-qualification refs and passing refs.
- Focused Gaussian submit-ready test covering missing canonical molecule and charge/spin readiness refs.
- Focused MD tests covering missing topology/force-field/method-profile/sampling refs and non-promotable MD boundary fields.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\servers\vasp.py tools\mcp\servers\gaussian.py tools\mcp\servers\md_analysis.py tools\mcp\servers\md_engine.py tools\mcp\servers\structure.py packages\chem_compute_core\tests\test_project_mcp_vasp_family.py packages\chem_compute_core\tests\test_project_mcp_gaussian.py packages\chem_compute_core\tests\test_project_mcp_md.py packages\chem_compute_core\tests\test_project_mcp_structure.py packages\chem_compute_gaussian\src\chem_compute_gaussian\toolkit.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- installed MCP cold-start `tools/list` and representative VASP/Gaussian/MD/structure target tool-call smokes

Risk gate:

- Stop if the batch computes reference states, constructs evidence packets, approves final input, weakens authorization, treats refs as persistent object truth, performs SSH/SLURM or real compute, mutates remote state, releases claims, imports legacy packages, adds dependencies without approval, or promotes capability/final success.

### TASK-0107 MCP source-artifact and submit-gate verification checkpoint

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/servers/structure.py`
- `tools/mcp/servers/vasp.py`
- `packages/chem_compute_core/tests/test_project_mcp_structure.py`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`

Implementation Evidence Check:

- capability_id: `capability.vasp.safe_submit_mcp`, MCP structure developer-tool source/canonical handoff surface
- repo_task_id: `TASK-0107`
- evidence_base: the user objective requires MCP to keep moving toward a real-compute-ready chain and explicitly rejects treating the previous boundary-gate batch as final completion. The next remaining direct bypass is that structure source records do not produce a bounded source artifact snapshot for canonicalization, and VASP safe-submit can still accept bare structure-package ref strings without a machine-checkable handoff summary.
- target_files_allowed: `tools/mcp/servers/structure.py`, `tools/mcp/servers/vasp.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_structure.py`, `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- source_artifact_boundary: local bounded snapshot and handoff manifest only; no product artifact store, no authoritative canonical object store, no persistent ref resolver, no final input approval, and no claim evidence.

Task readiness note:

- task_execution_status: `completed`
- dependency_gate: pass for extending existing MCP source-record, local POSCAR parsing, structure package, and VASP safe-submit gates; fail for durable source artifact storage, persistent canonical/system asset stores, TaskCenter/StateCenter ref resolution, evidence packet storage, claim release, or real compute.
- closure_gate: before = provider/fixture content could stop at source metadata or be converted through a loose local path, and VASP submit accepted ref-like strings without verifying the structure package summary; expected after = source record can produce a bounded local source artifact snapshot consumed by canonical package preparation, and VASP submit blocks bare/unverified structure refs.
- mock_debt_gate: source snapshots, canonical package summaries, and submit gates remain developer-tool handoff evidence; refs are not resolved against persistent product stores and cannot promote final input, scientific success, or claim evidence.
- mainline_eligibility: eligible because it reduces closed-loop distance on the user-specified source -> canonical package -> submit gate path and replaces a ref-only dry-run edge with a locally checkable handoff summary.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; improve MCP integration evidence and blocker strength only.

Completion standard:

- `structure_resolve_source_record` can optionally write a bounded local source artifact snapshot from fixture/live fetch content when explicitly requested, while preserving secret redaction and non-claim evidence ceilings.
- `structure_prepare_canonical_package` can consume a source record carrying a local source artifact snapshot path when no separate `structure_path` is supplied.
- The structure package includes a compact handoff manifest with source artifact, canonical object, conversion receipt, lineage, and task-family gate summary suitable for submit-gate verification.
- `submit_canonical_vasp_task` blocks structure-sensitive submissions when only bare structure refs are supplied and no verifiable structure package summary/manifest is present.
- Existing complete C2/manual fixture submit paths pass only when the structure package summary is internally consistent with the refs and passing structure gate.
- No real VASP/Gaussian/MD run, SSH, SLURM, remote mutation, final input approval, POTCAR content, durable artifact/canonical store, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- RED/GREEN focused structure test for source record snapshot -> canonical package handoff.
- RED/GREEN focused VASP safe-submit test for blocking bare/unverified structure package refs.
- Adjacent VASP submit regression selector covering complete C2/manual/provenance paths.
- Touched-file Ruff for structure/VASP MCP and tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- MCP installer sync and installed runtime marker/smoke for changed structure/VASP tools.

Risk gate:

- Stop if the batch turns local source snapshots into product artifact-store truth, resolves refs against nonexistent durable stores, approves final inputs, exposes raw secrets or POTCAR content, weakens authorization, performs SSH/SLURM or real compute, mutates remote state, releases claims, imports legacy packages, adds dependencies without approval, or promotes capability/final success.

### TASK-0108 MCP VASP input-bundle/POTCAR submit-handoff checkpoint

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/servers/vasp.py`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`

Implementation Evidence Check:

- capability_id: `capability.vasp.safe_submit_mcp`
- repo_task_id: `TASK-0108`
- evidence_base: the user objective requires MCP to move toward a real-compute-ready chain and rejects treating ref-only gates as terminal completion. After TASK-0107, the next direct bypass was that VASP safe-submit still trusted input-bundle/materialization refs without a machine-checkable input file and POTCAR safety summary.
- target_files_allowed: `tools/mcp/servers/vasp.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false
- potcar_boundary: order/hash/size/redaction metadata only; no POTCAR content preview, copy, publication, or final-input approval.

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for extending existing VASP MCP input compile, file validation, POTCAR order check, and safe-submit gate helpers; fail for durable input-bundle stores, persistent ref resolution, final input approval, authorized SSH/SLURM, and real compute.
- closure_gate: before = submit could proceed with bare input-bundle/materialization refs and no verifiable file/POTCAR summary; after = compile emits a local submit handoff and submit blocks missing/mismatched summaries, POTCAR content previews, POTCAR order mismatches, and false final-input/materialization permission claims.
- mock_debt_gate: scheduler submission remains fixture stdout, refs remain local handoff strings, and summaries remain MCP developer-tool evidence only.
- mainline_eligibility: eligible because it replaces a weak ref-only edge on the current source -> structure package -> input bundle -> submit path with a machine-checkable local handoff and forbidden-bypass tests.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; improve MCP hard-gate evidence only.

Completion standard:

- `vasp_input_bundle_compile` emits a submit handoff containing input bundle refs, file manifest hashes/sizes, materialization preflight refs, and a redacted POTCAR summary.
- `submit_canonical_vasp_task` blocks when input-bundle refs are supplied without a verifiable summary.
- Submit blocks POTCAR content previews, non-redacted POTCAR summaries, POTCAR order mismatches, file hash/size mismatches, and any summary that claims final input approval or materialization permission.
- Complete C2/manual/provenance fixture submit paths remain passable only with matching local file summaries.
- No final input approval, POTCAR content output, SSH/SLURM, real compute, remote mutation, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- RED/GREEN compile handoff test for `vasp_input_bundle_compile`.
- RED/GREEN submit tests for missing input-bundle summary and POTCAR content preview blocking.
- Focused submit selector covering compile handoff -> submit, C2, manual reproduction, and provenance paths.
- Touched-file Ruff for VASP MCP and tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- MCP installer sync and installed runtime marker check for changed VASP helpers.

Risk gate:

- Stop if the batch exposes POTCAR content, treats local hashes as product artifact-store truth, approves final inputs, grants materialization permission, performs SSH/SLURM or real compute, mutates remote state, resolves refs against nonexistent durable stores, releases claims, imports legacy packages, adds dependencies without approval, or promotes capability/final success.

### TASK-0113 MCP side-effect authorization hardening batch

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/servers/vasp.py`
- `tools/mcp/servers/gaussian.py`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_campaign.py`
- `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`

Implementation Evidence Check:

- capability_id: `capability.mcp.side_effect_authorization`
- repo_task_id: `TASK-0113`
- evidence_base: the user objective requires MCP tools to be usable for real calculation preparation and rejects treating dry-run or partial gates as final completion. After TASK-0110 through TASK-0112, the next direct bypass is that helper tools which write local files, execute remote file utilities, generate POTCARs, or plan scheduler rehome operations can be called without a uniform authorization blocker.
- target_files_allowed: `tools/mcp/servers/vasp.py`, `tools/mcp/servers/gaussian.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_vasp_campaign.py`, `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for extending existing MCP authorization helpers and no-real-compute fixture tests; fail for real SSH/SLURM execution, durable authorization stores, final input approval, and product artifact/provenance/evidence persistence.
- closure_gate: before = selected VASP/Gaussian helper tools can expose or execute write/rehome paths without a consistent authorization blocker; after = local writes, remote file writes, remote POTCAR generation, and scheduler rehome plans require inline or file authorization before side effects.
- mock_debt_gate: tests use MCP fixture calls and monkeypatched remote execution to avoid real compute; this remains developer-tool hardening evidence only.
- mainline_eligibility: eligible because it closes a direct side-effect bypass on the MCP real-compute preparation path.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add MCP hard-gate evidence only.

Completion standard:

- `prepare_vasp_restart` blocks local or remote `write=true` without authorization and performs no local or remote mutation.
- `generate_potcar_default` blocks local or remote `write=true` without authorization while preserving authorized local fixture writes.
- Gaussian checkpoint/file utility tools block remote write-producing calls without authorization before remote command execution.
- `remote_rehome_own_pending_gaussian_job` blocks non-dry-run rehome plans without authorization and exposes inline/file authorization consistently.
- Read-only/dry-run paths remain inspectable and no real SSH/SLURM/VASP/Gaussian command is executed.
- No persistent artifact store, final input approval, real compute, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- RED/GREEN focused tests for VASP restart/POTCAR no-authorization blockers.
- RED/GREEN focused tests for Gaussian remote file utility and rehome no-authorization blockers.
- Touched-file Ruff for VASP/Gaussian MCP and tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- MCP installer sync and installed router/domain smoke for the changed tools.

Risk gate:

- Stop if the batch performs real SSH/SLURM/VASP/Gaussian execution, deletes real remote files, exposes POTCAR content beyond existing licensed local fixture tests, grants final input approval, creates a persistent artifact/authorization store, weakens existing submit gates, releases claims, adds dependencies, imports legacy packages, or promotes capability/final success.

### TASK-0114 MCP real-run planning and parameter-reason gates

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/chem_mcp_server.py`
- `tools/mcp/servers/vasp.py`
- `tools/mcp/servers/gaussian.py`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/tests/test_project_mcp_router.py`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`
- `packages/chem_compute_core/tests/test_project_mcp_vasp_family.py`
- `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`

Implementation Evidence Check:

- capability_id: `capability.mcp.real_run_planning_parameter_gates`
- repo_task_id: `TASK-0114`
- evidence_base: `ChemCompute_MCP_Optimization_Analysis.md` recommends operator-facing real-run lifecycle planning, VASP/Gaussian parameter-reason gates, and VASP NEB endpoint consistency checks as high-value MCP optimizations before real compute.
- target_files_allowed: `tools/mcp/chem_mcp_server.py`, `tools/mcp/servers/vasp.py`, `tools/mcp/servers/gaussian.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_router.py`, `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`, `packages/chem_compute_core/tests/test_project_mcp_vasp_family.py`, `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for adding no-real-compute MCP planning/gate tools that reuse existing router, VASP, Gaussian, and authorization boundaries; fail for real SSH/SLURM execution, persistent stores, final input approval, and scientific claim release.
- closure_gate: before = operators must manually infer real-run order and parameter explanations are not separately checkable through MCP; after = router lists the required real-run sequence and VASP/Gaussian expose parameter-reason gates while NEB endpoint mismatch is blocked before submit.
- mock_debt_gate: focused tests use local MCP subprocesses and direct function calls only; this remains developer-tool gate evidence, not real compute validation.
- mainline_eligibility: eligible because it reduces real-compute misuse risk and closes parameter-explanation and NEB endpoint gaps identified by the MCP optimization analysis.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add MCP planning/gate evidence only.

Completion standard:

- Router exposes a write-free real-run plan for VASP and Gaussian that lists decision/source/input/parameter/authorization/submit/status/collect/parse/qualification/record steps and states scheduler/parser success is not scientific success.
- VASP exposes parameter-reason coverage for critical INCAR and task-family parameters, requiring either decision refs or a manual reproduction contract.
- Gaussian exposes parameter-reason coverage for route, Link0 resources, charge, and multiplicity, requiring either decision refs or a manual reproduction contract.
- VASP exposes a NEB endpoint consistency gate that blocks atom-count/species-order/count/image mismatches and warns on common NEB setting gaps.
- No real SSH/SLURM/VASP/Gaussian command is executed; no persistent artifact store, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- Focused tests for router real-run VASP/Gaussian plan sequence.
- Focused tests for VASP parameter-reason PASS/BLOCK and NEB reason coverage.
- Focused tests for Gaussian parameter-reason PASS/BLOCK.
- Focused tests for VASP NEB endpoint consistency PASS/BLOCK/warning.
- Touched-file Ruff for router, VASP, Gaussian, and tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- MCP installer sync and installed router/domain smoke for the new tools.

Risk gate:

- Stop if the batch performs real SSH/SLURM/VASP/Gaussian execution, creates a second runner, adds heavy scientific dependencies, approves final inputs, creates persistent artifact/authorization stores, exposes POTCAR content, weakens existing submit authorization gates, releases claims, imports legacy packages, copies external code, or promotes capability/final success.

### TASK-0115 MCP real-run lifecycle facade batch

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/chem_mcp_server.py`
- `tools/mcp/servers/remote_cluster.py`
- `tools/mcp/servers/vasp.py`
- `tools/mcp/servers/gaussian.py`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/tests/test_project_mcp_router.py`

Implementation Evidence Check:

- capability_id: `capability.mcp.real_run_lifecycle_facade`
- repo_task_id: `TASK-0115`
- evidence_base: `ChemCompute_MCP_Optimization_Analysis.md` recommends a unified lifecycle facade for status, preview, collect, parse, qualify, record, and cancel behavior, while keeping authorization and result qualification boundaries separate.
- target_files_allowed: `tools/mcp/chem_mcp_server.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_router.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for adding router-level lifecycle facade tools that delegate to existing MCP domain tools and preserve original authorization behavior; fail for real SSH/SLURM execution, new runner/provider abstraction, persistent stores, final input approval, and scientific claim release.
- closure_gate: before = real-run plan lists steps but operators must call status/progress/parse/qualify tools one-by-one and may confuse scheduler/parser success with scientific success; after = router exposes unified lifecycle entrypoints that combine or route status, preview, collect, parse, and qualify actions with explicit non-promotion boundaries.
- mock_debt_gate: focused tests use local MCP subprocesses and monkeypatched/router fixture calls only; this remains developer-tool integration evidence, not real compute validation.
- mainline_eligibility: eligible because it reduces real-compute misuse risk and closes the lifecycle-facade gap identified by the MCP optimization analysis.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add MCP lifecycle-facade evidence only.

Completion standard:

- Router exposes a status facade for VASP and Gaussian that combines scheduler detail with engine progress where arguments allow and states scheduler completion is not scientific success.
- Router exposes a bounded preview facade that only routes to existing read-only remote preview/tail tools and marks preview content as non-evidence.
- Router exposes collect/parse/qualify routing helpers that return the exact target MCP server/tool/argument plan or delegated result while preserving the target tool's authorization behavior.
- Unsupported engines/actions return clear blockers rather than guessing.
- No real SSH/SLURM/VASP/Gaussian command is executed by tests; no persistent artifact store, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- Focused tests for VASP/Gaussian real-run status facade non-promotion and target routing.
- Focused tests for preview, collect, parse, and qualify lifecycle routing boundaries.
- Touched-file Ruff for router and tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- MCP installer sync and installed router smoke for the new lifecycle facade tools.

Risk gate:

- Stop if the batch performs unauthorized SSH/SLURM/VASP/Gaussian execution, transfers real artifacts in tests, creates a second runner/provider abstraction, adds heavy scientific dependencies, approves final inputs, creates persistent artifact/authorization stores, exposes POTCAR content, weakens existing submit/transfer authorization gates, releases claims, imports legacy packages, copies external code, or promotes capability/final success.

### TASK-0116 MCP real-run record/cancel facade batch

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/chem_mcp_server.py`
- `tools/mcp/servers/authorization.py`
- `tools/mcp/servers/remote_cluster.py`
- `tools/mcp/servers/gaussian.py`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/tests/test_project_mcp_router.py`

Implementation Evidence Check:

- capability_id: `capability.mcp.real_run_record_cancel_facade`
- repo_task_id: `TASK-0116`
- evidence_base: `ChemCompute_MCP_Optimization_Analysis.md` recommends completing the unified lifecycle facade with `record_real_run` and `cancel_real_run`, mapping record to authorization execution records and cancel to authorization-gated scheduler cancellation.
- target_files_allowed: `tools/mcp/chem_mcp_server.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_router.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for adding router-level record/cancel facade tools that delegate to existing authorization and remote-cluster MCP domain tools; fail for new runner/provider abstractions, real remote cancellation in tests, persistent artifact/evidence stores, final input approval, and scientific claim release.
- closure_gate: before = lifecycle facade covers status/preview/collect/parse/qualify but record/cancel remain outside the operator-facing router path; after = router exposes execution-record and cancel planning/delegation with explicit execute flags, authorization boundaries, unsupported-engine blockers, and non-promotion boundaries.
- mock_debt_gate: tests use local temporary authorization records and no-authorization cancel blockers only; this remains developer-tool integration evidence, not real compute or real scheduler cancellation validation.
- mainline_eligibility: eligible because it closes two remaining lifecycle steps from the MCP optimization analysis and reduces misuse risk around records and scheduler cancellation.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add MCP record/cancel facade evidence only.

Completion standard:

- Router exposes an execution-record facade that plans by default, delegates to `authorization_record_execution` only when `execute=true`, writes only a local execution record in tests, and never promotes records to scientific evidence.
- Router exposes a cancel facade that plans by default, delegates only to existing authorization-gated cancel tools when `execute=true`, blocks unsupported engines such as VASP when no registered cancel tool exists, and does not run real scheduler cancellation in tests.
- Record/cancel responses preserve explicit non-promotion boundaries and distinguish local record writes from remote scheduler mutation.
- No real SSH/SLURM/VASP/Gaussian command is executed by tests; no persistent artifact store, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- Focused tests for execution-record planning/writing and cancel planning/blocking boundaries.
- Touched-file Ruff for router and tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- MCP installer sync and installed router smoke for the new record/cancel facade tools.

Risk gate:

- Stop if the batch performs unauthorized SSH/SLURM/VASP/Gaussian cancellation, creates a second runner/provider abstraction, adds heavy scientific dependencies, approves final inputs, creates persistent artifact/authorization stores beyond existing execution-record helper behavior, weakens existing authorization gates, releases claims, imports legacy packages, copies external code, or promotes capability/final success.

### TASK-0117 MCP real-run preflight/submit facade batch

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/chem_mcp_server.py`
- `tools/mcp/servers/vasp.py`
- `tools/mcp/servers/gaussian.py`
- `tools/mcp/servers/remote_cluster.py`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/tests/test_project_mcp_router.py`

Implementation Evidence Check:

- capability_id: `capability.mcp.real_run_preflight_submit_facade`
- repo_task_id: `TASK-0117`
- evidence_base: `ChemCompute_MCP_Optimization_Analysis.md` recommends completing the unified real-run lifecycle with prepare/preflight/submit routing while preserving authorization and result qualification boundaries.
- target_files_allowed: `tools/mcp/chem_mcp_server.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_router.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for adding router-level preflight and submit facades that delegate to existing VASP/Gaussian MCP domain tools and preserve those tools' authorization behavior; fail for new runner/provider abstractions, unauthorized real SSH/SLURM execution, persistent stores, final input approval, and scientific claim release.
- closure_gate: before = lifecycle facade covers plan/status/preview/collect/parse/qualify/record/cancel but submit readiness and submit delegation remain outside the operator-facing router path; after = router exposes planned-by-default preflight and submit entrypoints for VASP/Gaussian with explicit execute flags, target tool calls, authorization preservation, and non-promotion boundaries.
- mock_debt_gate: focused tests use function-level routing and local fixture blockers only; this remains developer-tool integration evidence, not real compute validation.
- mainline_eligibility: eligible because it closes the submit-facing lifecycle gap identified by the MCP optimization analysis without adding stores, final approvals, or a second runner.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add MCP preflight/submit facade evidence only.

Completion standard:

- Router exposes a preflight facade that plans by default, delegates VASP to the existing read-only submission preflight and Gaussian to the existing submit-ready dry-run path only when `execute=true`, and returns clear blockers for unsupported engines.
- Router exposes a submit facade that plans by default, delegates only to existing VASP/Gaussian submit tools when `execute=true`, and preserves missing-authorization blockers without performing unauthorized side effects.
- Responses distinguish planned routing, actual scheduler submission, local fixture writes, and scientific success boundaries.
- No new runner/provider, persistent artifact store, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- Focused tests for preflight/submit planning and missing-authorization blocking.
- Touched-file Ruff for router and tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- MCP installer sync and installed router smoke for the new preflight/submit facade tools.

Risk gate:

- Stop if the batch performs unauthorized SSH/SLURM/VASP/Gaussian submit, creates a second runner/provider abstraction, adds heavy scientific dependencies, approves final inputs, creates persistent artifact/authorization stores, weakens existing authorization gates, releases claims, imports legacy packages, copies external code, or promotes capability/final success.

### TASK-0118 MCP real-run Gaussian collect and transfer authorization hardening

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/chem_mcp_server.py`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/tests/test_project_mcp_router.py`
- `ChemCompute_MCP_Optimization_Analysis.md`
- `chem-real-compute-orchestration`, `chem-vasp-real-compute-runbook`, and `chem-gaussian-real-compute-runbook` skills

Implementation Evidence Check:

- capability_id: `capability.mcp.real_run_lifecycle_facade`
- repo_task_id: `TASK-0118`
- evidence_base: `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills require collect to be a first-class lifecycle step and keep artifact transfer separate from scientific success.
- target_files_allowed: `tools/mcp/chem_mcp_server.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_router.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for wiring the existing Gaussian output collector into the router lifecycle facade; fail for new runner/provider abstractions, unauthorized real SSH/SLURM execution, persistent stores, final input approval, and scientific claim release.
- closure_gate: before = the router treated Gaussian collect as a missing lifecycle tool even though the remote-transfer collector existed; after = Gaussian collect routes to the existing collector, local collection can produce a manifest, and remote transfer through the facade blocks without authorization.
- mock_debt_gate: focused tests use local Gaussian output fixtures and missing-authorization blockers only; this remains developer-tool integration evidence, not authorized remote collect validation.
- mainline_eligibility: eligible because it removes a false collect gap and hardens remote artifact transfer admission without adding stores, final approvals, or a second runner.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add MCP collect-routing and authorization-boundary evidence only.

Completion standard:

- Router routes Gaussian collect to `remote_collect_gaussian_outputs` instead of returning a missing-tool acceptance gap.
- Local Gaussian collect smoke copies bounded output fixtures, writes a manifest, and keeps parser/scientific-success promotion false.
- VASP and Gaussian remote collect through the real-run facade require authorization when `execute=true`; missing tickets return `BLOCK` before remote artifact transfer.
- No new runner/provider, persistent artifact store, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_router.py -k lifecycle`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`
- MCP installer sync and installed router smoke for Gaussian local collect plus VASP/Gaussian remote collect no-authorization blockers.

Risk gate:

- Stop if the batch performs unauthorized SSH/SLURM/VASP/Gaussian execution, performs unauthorized remote transfer, creates a second runner/provider abstraction, adds heavy scientific dependencies, approves final inputs, creates persistent artifact/authorization stores, weakens existing authorization gates, releases claims, imports legacy packages, copies external code, or promotes capability/final success.

### TASK-0119 MCP real-run parser backend receipt hardening

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/chem_mcp_server.py`
- `tools/mcp/servers/gaussian.py`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/tests/test_project_mcp_router.py`
- `ChemCompute_MCP_Optimization_Analysis.md`
- `chem-real-compute-orchestration`, `chem-vasp-real-compute-runbook`, and `chem-gaussian-real-compute-runbook` skills

Implementation Evidence Check:

- capability_id: `capability.mcp.real_run_lifecycle_facade`
- repo_task_id: `TASK-0119`
- evidence_base: `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills require parse success, Gaussian normal termination, result qualification, evidence packet construction, and claim release to remain separate lifecycle boundaries.
- target_files_allowed: `tools/mcp/chem_mcp_server.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_router.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for routing the existing Gaussian text parser and cclib-backed fchk parser through the real-run parse facade; fail for new parser dependencies, unauthorized remote reads/writes, persistent artifact stores, final input approval, evidence packet construction, claim release, and scientific-success promotion.
- closure_gate: before = real-run parse delegated to parsers but did not return a machine-readable parser-backend receipt and Gaussian parse selection was fixed to text-summary; after = parse routing records the selected backend, supports explicit cclib fchk routing, and blocks unknown Gaussian parser requests with a standard acceptance gap.
- mock_debt_gate: tests use local parser text/path fixtures and planned cclib routing only; this remains developer-tool integration evidence, not authorized remote parsing or result qualification.
- mainline_eligibility: eligible because it strengthens the parse-to-qualify boundary on the real-run lifecycle path without adding stores, final approvals, or a second runner.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add MCP parse-routing and parser-boundary evidence only.

Completion standard:

- Real-run parse returns a parser-backend receipt for VASP and Gaussian parser routes.
- Gaussian parse supports explicit text-summary and cclib-backed fchk parser routing through existing domain tools.
- Unknown Gaussian parser requests return `BLOCK` with a standard MCP acceptance gap.
- Parser success and Gaussian normal termination remain explicitly non-promotable and cannot become scientific success, claim evidence, or publication readiness.
- No new runner/provider, persistent artifact store, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_router.py::test_compute_router_lifecycle_facades_route_without_promotion -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_router.py -k lifecycle`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`
- MCP installer sync and installed router smoke for Gaussian text-summary parse, Gaussian cclib fchk parse plan, and unknown-parser blocker.

Risk gate:

- Stop if the batch performs unauthorized SSH/SLURM/VASP/Gaussian execution, performs unauthorized remote transfer, creates a second runner/provider abstraction, adds parser dependencies, approves final inputs, creates persistent artifact/authorization stores, weakens existing authorization gates, releases claims, imports legacy packages, copies external code, or promotes parser success to scientific success.

### TASK-0120 MCP real-run status evidence completeness hardening

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `tools/mcp/README.md`
- `tools/mcp/chem_mcp_server.py`
- `tools/mcp/servers/remote_cluster.py`
- `tools/mcp/servers/gaussian.py`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_core/tests/test_project_mcp_router.py`
- `ChemCompute_MCP_Optimization_Analysis.md`
- `chem-real-compute-orchestration`, `chem-vasp-real-compute-runbook`, and `chem-gaussian-real-compute-runbook` skills

Implementation Evidence Check:

- capability_id: `capability.mcp.real_run_lifecycle_facade`
- repo_task_id: `TASK-0120`
- evidence_base: the real-compute runbook skills require VASP/Gaussian monitoring to pair scheduler state with bounded engine progress/log evidence and forbid treating scheduler completion as scientific success.
- target_files_allowed: `tools/mcp/chem_mcp_server.py`, `tools/mcp/README.md`
- test_files_allowed: `packages/chem_compute_core/tests/test_project_mcp_router.py`
- ledger_files_allowed: `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `OSS_REUSE_LEDGER.md`, `RISK_REGISTER.md`
- dependency_change_allowed: false
- capability_promotion_allowed: false

Task readiness note:

- task_execution_status: `completed_task`
- dependency_gate: pass for strengthening the existing router status facade over existing scheduler/progress tools; fail for new remote runners, direct SSH/sbatch workarounds, authorization bypasses, persistent stores, final input approval, evidence packet construction, claim release, and scientific-success promotion.
- closure_gate: before = executed status calls could return outer `ok` even when engine progress evidence was skipped or missing; after = status calls expose evidence completeness and return `REVIEW` for scheduler-only evidence or `BLOCK` for no evidence.
- mock_debt_gate: focused tests use scheduler/progress fixtures only; this remains developer-tool integration evidence, not authorized remote monitoring validation.
- mainline_eligibility: eligible because it closes a real-compute monitor misuse path called out by both VASP and Gaussian runbooks.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion; add MCP monitoring-boundary evidence only.

Completion standard:

- Real-run status returns `status_evidence_complete`, `monitoring_evidence_status`, observed-evidence flags, and blockers.
- VASP/Gaussian status with scheduler evidence and engine progress evidence remains `ok`/`PASS`.
- VASP/Gaussian scheduler-only status returns `REVIEW` with `engine_progress_evidence_missing`.
- Calls with no scheduler or progress evidence return `BLOCK`.
- Scheduler completion remains explicitly non-promotable and cannot become scientific success, claim evidence, or publication readiness.
- No new runner/provider, persistent artifact store, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_router.py::test_compute_router_real_run_status_combines_vasp_scheduler_and_progress -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_router.py -k lifecycle`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`
- MCP installer sync and installed router smoke for complete VASP status and scheduler-only VASP/Gaussian `REVIEW` status.

Risk gate:

- Stop if the batch performs unauthorized SSH/SLURM/VASP/Gaussian execution, performs unauthorized remote transfer, creates a second runner/provider abstraction, approves final inputs, creates persistent artifact/authorization stores, weakens existing authorization gates, releases claims, imports legacy packages, copies external code, or promotes scheduler completion to scientific success.

### TASK-0057 Adopt production-first execution defaults

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`
- `docs/execution/DECISION_LOG.md`
- `docs/execution/RISK_REGISTER.md`

Completion standard:

- `AGENTS.md` contains one production-first execution rule that makes mature production libraries, official tools, current Chem Compute abstractions, official/OSS/primary-source research, and authorized real validation the default implementation path.
- The rule states that dependency size, installation work, API churn, or cluster validation needs are not reasons to hand-write substitutes when real behavior is needed; versions and behavior must be registered and covered by contract tests instead.
- The rule allows local parsing, dependency installation, and isolated real compute validation on authorized idle resources by default, while preserving destructive-operation, non-idle resource, other-user file/job, credential, shared-data, authorization-boundary, contract, test, evidence, and logging guardrails.
- No product code, new workflow document, package boundary, new dependency, or compute run is added by this process-only task.

Verification:

- `uv run python tools\verify_repo_contracts.py`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the change weakens authorization logging, evidence ceilings, package boundaries, credential safety, shared-resource isolation, other-user job/file protection, contract testing, required ledgers, or repository verification.

### TASK-0023 Add CLI campaign spec inline validation dry-run

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/07_WORKFLOW_DAG_CONTRACT.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/13_CLI_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_cli/AGENTS.md`
- `packages/chem_compute_campaign/AGENTS.md`

Completion standard:

- `chem-compute validate campaign-spec --spec <json>` emits the same machine-readable validation schema as `--spec-file <path>`.
- CLI code accepts exactly one of `--spec` or `--spec-file`, parses inline JSON object values as CLI parameter errors when invalid, delegates validation to `chem_compute_campaign.build_campaign_spec_validation_cli_payload`, and serializes successful output.
- Campaign code remains the owner of spec validation; no new schema engine, provider call, plugin renderer, runner submission, real compute, SSH, SLURM, database/object-store/vector-store write, queue consumer, persistent campaign state, or claim release is added.
- Current Chem Compute contracts, OSS inline JSON validation alternatives, and legacy spec/manifest validation alternatives are compared and recorded.

Verification:

- CLI `validate campaign-spec --spec` unit tests with JSON output assertions.
- Existing `validate campaign-spec --spec-file` tests remain green.
- `uv run python tools/verify_repo_contracts.py`
- `uv run pytest`
- `uv run pre-commit run --all-files`

Risk gate:

- Stop if the slice requires real compute, SSH, SLURM, live provider calls, plugin renderer calls, runner submission, database/object-store/vector-store writes, queue consumers, accepted/external scientific claim eligibility, a duplicated schema/workflow engine, direct engine imports in CLI, production imports from legacy/tools/tests/examples, or hard-coded secrets/hosts/accounts.

### TASK-0069 Add unified research-backed engine recommendation router

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/10_KNOWLEDGE_OS_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/19_EXTERNAL_REFERENCE_SOURCES.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `packages/chem_compute_core/AGENTS.md`
- `packages/chem_compute_lit/AGENTS.md`

Completion standard:

- `chem-compute` exposes `chem_compute_recommend_engine_settings` as a stable read-only router tool.
- The tool returns a structured `evidence_search_plan` for Codex web search, Firecrawl page extraction, Crossref, OpenAlex, Semantic Scholar, official documentation, and OA access routes.
- The tool accepts `external_evidence_results`, normalizes source refs/types/roles, reuses `chem_compute_lit` source quality gates when available, and rejects background-only source types when offered as parameter evidence.
- VASP requests delegate to the existing `vasp_recommend_task_settings` result without copying VASP recommendation logic into the router.
- Unsupported engines such as ORCA return `BLOCK` with a search plan and clear blocker instead of fabricated settings.
- Output explicitly states that MCP does not invoke host web search, write inputs, submit jobs, create ResearchDecisionPackage/MethodDecision/ParameterDecisionSet, certify scientific acceptance, promote final inputs, or release claims.
- Current Chem Compute contracts, ARS source-access policy, official/scholarly metadata routes, existing `chem_compute_lit` gates, and existing VASP recommender reuse are compared and recorded.

Verification:

- RED/GREEN router tests assert tool discovery, VASP delegation, search-plan providers, external evidence gating, and unsupported-engine blocking.
- Adjacent MCP selector asserts existing router discovery and VASP recommender behavior remains green.
- `uv run ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_servers.py`
- `uv run python -m compileall tools\mcp\chem_mcp_server.py`
- `uv run python tools\verify_repo_contracts.py`
- `uv run pre-commit run --all-files`
- Local Codex MCP installer sync and installed-wrapper JSON-RPC smoke for `chem_compute_recommend_engine_settings`.

Risk gate:

- Stop if the slice requires live provider calls from inside MCP, credentials, web-search execution by the MCP process, real compute, SSH/SLURM mutation, input writes, product StateCenter/TaskCenter writes, artifact promotion, accepted/external scientific claims, final method/parameter decisions, final input compilation, engine-specific recommendation logic outside the owning engine/tool, or production imports from tools/tests/examples/legacy code.

### TASK-0070 Add MLIP MCP runtime wrapper and public-weight routing

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/COMPONENT_REGISTRY.md`
- `docs/execution/INTERFACE_REGISTRY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/COMPUTE_RUN_REGISTRY.md`

Completion standard:

- `chem-mlip` exposes CHGNet, SevenNet, and MatterSim model/weight discovery, explicit/default weight selection, CPU single-structure score, bounded short relaxation, batch manifest/run/status/collect, and model-agreement summary tools.
- The MCP dispatcher registers `chem-mlip`, validates tool arguments before handler execution, and redacts inline authorization tokens in returned payloads.
- Remote MLIP operations require authorization or return a dry-run preview; successful authorized probes remain MLIP prescreen/developer-tool evidence only.
- Public installed CHGNet/SevenNet/MatterSim weights are routed through package/runtime loaders and explicit checkpoint refs without adding repo dependencies or promoting predictions to final science.
- Existing remote shell and scheduler mutation tools block P4/P5 side effects without authorization.

Verification:

- `uv run pytest packages\chem_compute_core\tests\test_project_mcp_servers.py -q -k "mlip"`
- `uv run pytest packages\chem_compute_core\tests\test_project_mcp_servers.py -q -k "compute_router_mcp_lists_and_calls_all_domain_servers or mlip"`
- `uv run ruff check tools\mcp\servers\mlip.py tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_servers.py`
- `uv run python -m compileall tools\mcp`
- `uv run python tools\verify_repo_contracts.py`
- Authorized yzw-cluster CPU-only CHGNet and SevenNet smoke probes under `/home/gengzi/yzw/mlip_runtime`.

Risk gate:

- Stop if the slice requires Slurm/GPU allocation, model training, writes outside `/home/gengzi/yzw/mlip_runtime`, credentials, non-public model assets, product runner/artifact/provenance promotion, StateCenter/TaskCenter writes, DFT acceptance, scientific claim release, final method/parameter authority, or production imports from tools/tests/examples/legacy code.

### TASK-0071 Repoint Chem Compute MCP wrapper protocol Python to managed B-drive env

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `tools/mcp/README.md`

Completion standard:

- `tools/mcp/install_local_codex_mcp.ps1` keeps Codex MCP files under `C:\Users\<you>\.codex\mcp` and project MCP source under `tools\mcp`, but embeds an explicit `-ProtocolPython` into generated `chem-*.ps1` wrappers.
- Generated wrappers prefer `CHEM_COMPUTE_PROTOCOL_PYTHON`, then the installed protocol Python, then the managed B-drive main environment fallback.
- Local pre-commit hooks use a repository wrapper that sets `UV_PROJECT_ENVIRONMENT` to the managed B-drive environment when present and clears unrelated `PYTHONPATH` contamination.
- Codex `config.toml` update behavior remains scoped to managed Chem Compute MCP entries and preserves unrelated MCP entries.
- No real compute, SSH, SLURM, remote mutation, product artifact promotion, or scientific acceptance is performed.

Verification:

- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_project_mcp_servers.py::test_local_codex_mcp_installer_embeds_protocol_python_in_wrappers -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_project_mcp_servers.py -q -k "local_codex_mcp_installer"`
- PowerShell parser check for `tools\mcp\install_local_codex_mcp.ps1`
- `tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -ProtocolPython B:\Chem_Compute\.venv-main\Scripts\python.exe -UpdateConfig -ConfigProfile router`
- Installed-wrapper content check for embedded B-drive protocol Python.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pre_commit run --all-files`

Risk gate:

- Stop if the slice requires moving `.codex\mcp`, moving project `tools\mcp`, replacing unrelated MCP entries, deleting language environments, remote compute actions, credentials, or changes to scientific/tool business handlers.

### TASK-0072 Optimize fast-start context and B-drive runtime routing

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `tools/mcp/README.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\README_实施规格层说明.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\VERSION_DRIFT_MAINTENANCE.md`

Completion standard:

- `tools/start_task_context.py` prints the minimum task-start context: design index health, matching implementation-queue entry, code graph freshness, target files, focused tests, and index/tool next actions.
- Root execution docs route future work through design-tree vector retrieval, code-review-graph structure/impact context, and Serena symbol navigation before broad manual reading.
- Active MCP/tooling Python defaults use `B:\Chem_Compute` managed environments instead of project `.venv` or old D-drive Python paths.
- Design-tree maintenance uses tiered synchronization: ordinary slices update only minimal status/evidence, while stage closeout refreshes overview/audit/index state.
- No product runtime capability, scientific default, real compute path, remote mutation, or claim eligibility is changed.

Verification:

- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --capability-id capability.research.question_intake`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\design_kb.py verify --docs-root "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树" --provider offline --json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\design_kb.py query "快速开工 索引 code-review-graph Serena 分级同步" --provider offline --query-mode lexical --top-k 5 --json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest packages\chem_compute_core\tests\test_project_mcp_servers.py -q -k "local_codex_mcp_installer"`
- `B:\Chem_Compute\.venv-main\Scripts\ruff.exe check` on touched Python files.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`

Risk gate:

- Stop if the change reintroduces D-drive language environment defaults, makes design-tree indexes product runtime dependencies, refreshes broad design docs for ordinary implementation progress, or treats developer-tool output as capability promotion or scientific evidence.

### TASK-0121 MCP real-run qualification blocker propagation

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router repair after `TASK-0120`.
- Dependency gate: pass for reusing the existing router and VASP qualification tool; fail for real compute, final input approval, claim release, or capability promotion.
- Closure gate: improves the real-run lifecycle facade by ensuring rejected or blocked qualification results cannot be hidden by a successful tool call wrapper.
- Mock/dry-run debt gate: local fixture and installed-router smoke only; this does not replace authorized remote result qualification or evidence packet construction.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_qualify` propagates target qualification outcomes: rejected, blocked, failed, or unknown results must not return outer `ok`.
- VASP fixture qualification missing required result refs returns outer `BLOCK` through the router, while keeping target-call status and target-result status visible.
- Promotion and publication flags remain false.
- Installed Codex MCP runtime is synchronized and proves the same blocker behavior.

Verification:

- RED/GREEN focused router qualification test or equivalent narrow direct smoke.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for rejected VASP qualification.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0145 SYS-T0039 Implement VASP input renderer

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/PRODUCTION_GAP_LEDGER.md`
- `packages/chem_compute_vasp/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0145`
- system_completion_task_id: `SYS-T0039`
- task_execution_status: `completed_task`
- dependency_gate: pass only for consuming existing shared `CanonicalStructure`, `CoordinateSet`, `MethodProfile`, decision references, and VASP preview/audit contracts. The completed `SYS-T0038` audit proves the preview is insufficient. It does not permit an engine-local artifact store, runner, authorization system, or direct `tools/mcp` import.
- closure_gate: before = VASP can only produce no-write placeholder previews. After = a deterministic in-memory renderer produces POSCAR, INCAR, KPOINTS, and a licensed-content-free POTCAR manifest from explicitly supplied structure, method-profile, parameter, and pseudopotential-policy inputs. It does not materialize files or approve execution.
- mock_debt_gate: fixture-only renderer tests cannot prove pseudopotential licensing, final input approval, filesystem materialization, VASP executable compatibility, scheduler readiness, real-compute evidence, scientific acceptance, or capability promotion.
- mainline_eligibility: eligible because the renderer replaces the current placeholder input preview on the VASP production path while preserving the later preflight, authorization, and runner gates.
- allowed_action_mode: `implementation_allowed`
- capability_promotion_target: no promotion. Record only deterministic renderer and boundary-test evidence.

Completion standard:

- The renderer requires caller-supplied, versioned VASP method-profile and parameter-decision provenance; it supplies no scientific parameter defaults.
- It deterministically renders POSCAR, INCAR, and KPOINTS in memory from explicit structure and VASP-domain inputs.
- It requires a pseudopotential policy manifest, records only safe identifiers and hashes, and never reads, selects, or emits POTCAR content.
- Missing method/profile/parameter provenance, invalid structure geometry, or missing pseudopotential policy is rejected before a render receipt is emitted.
- The result remains no-write, non-authorizing, non-executing, and ineligible as a scientific result.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests/test_input_preview_compile.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_vasp\src\chem_compute_vasp\input_compile.py packages\chem_compute_vasp\src\chem_compute_vasp\__init__.py packages\chem_compute_vasp\tests\test_input_preview_compile.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split the task if it selects a scientific method, changes a method profile, adds or adopts a dependency, reads or writes licensed POTCAR content, materializes files, creates a run directory, dispatches a runner, accesses SSH/SLURM, writes durable stores, releases claims, creates scientific conclusions, or promotes a capability.

Completion record:

- Completed in `INIT-0242` with deterministic in-memory rendering and no scientific default selection, POTCAR-content access, file materialization, execution approval, real compute, claim release, or capability promotion.

### TASK-0146 SYS-T0040 VASP preflight and runner submit package

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_vasp/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0146`
- system_completion_task_id: `SYS-T0040`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0039` rendered-input receipts, existing core `ExecutionPackage`, `RunnerSubmitRequest`, `MaterializedInputBundle`, and `ComputeAuthorization` contracts. Fail for POTCAR selection/content, materialization, runner invocation, remote mutation, real compute, stores, claim release, or promotion.
- closure_gate: before = VASP exposes only a blocked execution preview. After = preflight can reject incomplete inputs and create a typed core runner-submit request only when external final-input approval, policy gate, authorization scope, resources, stop conditions, and expected artifacts are explicit.
- mock_debt_gate: local DTO validation cannot prove file existence, licensed pseudopotential provenance, runner transport, scheduler submission, collected artifacts, VASP execution, or scientific acceptance.
- mainline_eligibility: eligible because it consumes the completed renderer and closes the next explicit no-side-effect handoff to the shared runner port.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve a no-dispatch execution-package ceiling.

Completion standard:

- Preflight rejects missing final-input approval, POTCAR policy gate, required files, resource budget, stop conditions, or authorization scope.
- A complete no-side-effect request produces an `ExecutionPackage` and `RunnerSubmitRequest` that agree on task, runner profile, authorization, inputs, artifacts, and stop conditions.
- No function invokes a runner, writes inputs, creates a directory, calls SSH/SLURM, or reports scientific success.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests/test_domain_chain_preview.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_vasp\src\chem_compute_vasp\preflight.py packages\chem_compute_vasp\src\chem_compute_vasp\execution_preview.py packages\chem_compute_vasp\src\chem_compute_vasp\__init__.py packages\chem_compute_vasp\tests\test_domain_chain_preview.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task selects a method/profile, selects or accesses POTCAR content, materializes inputs, calls a runner, submits or cancels a job, modifies remote state, writes a store, adds a dependency, releases a claim, creates a scientific conclusion, or promotes capability.

Completion record:

- Completed in `INIT-0243` with a typed, no-dispatch VASP handoff to the existing shared runner port. The package rejects incomplete inputs, missing approval or POTCAR policy, scope mismatches, resource overages, and missing authorized stop conditions; it neither invokes the runner nor materializes files.

### TASK-0147 SYS-T0041 VASP parser and post-processing

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_vasp/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0147`
- system_completion_task_id: `SYS-T0041`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0040` no-dispatch handoff, existing `ParsedResult`, `EvidenceRecord`, `ProvenanceEvent`, and qualification contracts. Fail for output collection, file-system reads in production code, full VASP I/O dependency adoption, remote mutation, real compute, claim release, or promotion.
- closure_gate: before = only OSZICAR fixture replay exists. After = in-memory realistic OUTCAR, vasprun.xml, and CONTCAR fixtures produce energy, force, convergence, and structure summaries bound to source artifact, provenance, and evidence refs; malformed output is explicit parser failure.
- mock_debt_gate: local fixtures cannot prove remote artifact integrity, full-output compatibility, VASP execution, reference-state coherence, scientific convergence, accepted adsorption energy, or capability promotion.
- mainline_eligibility: eligible because the task fills the next VASP production-chain gap without invoking a runner or changing a method profile.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve fixture-replay and engineering-validation ceilings.

Completion standard:

- Parser tests use OUTCAR, vasprun.xml, and CONTCAR-like fixtures, extract energy, force, completion, convergence, and structure summaries, and bind every output to artifact/provenance/evidence contracts.
- Malformed vasprun input becomes an explicit failed parser gate rather than a false success or uncaught result.
- Fixture adsorption-energy arithmetic requires caller-supplied reference and method refs and remains blocked from scientific use.
- No parser or analysis path collects files, invokes a runner, accesses SSH/SLURM, writes a store, or reports scientific success.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests/test_output_fixture_parse.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_vasp\src\chem_compute_vasp\parse.py packages\chem_compute_vasp\src\chem_compute_vasp\analyze.py packages\chem_compute_vasp\src\chem_compute_vasp\__init__.py packages\chem_compute_vasp\tests\test_output_fixture_parse.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task adds a dependency, attempts a full VASP I/O implementation, collects files, dispatches a runner, accesses SSH/SLURM, writes durable state, changes scientific defaults, accepts a scientific claim, or promotes capability.

Completion record:

- Completed in `INIT-0244` with standard-library fixture parsing only. Parsed output and fixture adsorption-energy summaries remain engineering-validation evidence, with explicit no-real-compute and no-scientific-claim gates.

### TASK-0148 SYS-T0042 VASP recovery policy

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_vasp/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0148`
- system_completion_task_id: `SYS-T0042`
- task_execution_status: `completed_task`
- dependency_gate: pass for using `SYS-T0041` fixture parser gates and existing core `FailureRecord`/`RecoveryPlan` contracts. Fail for retry execution, restart-file manipulation, artifact collection, queue inspection, remote mutation, real compute, claim release, or promotion.
- closure_gate: before = SCF/ionic/parser/reference cases only. After = review-only plans also classify stale static-from-relax, missing artifact, and queue/scheduler failure cases with explicit evidence and authorization gates.
- mock_debt_gate: local plans cannot prove restart lineage, artifact recollection, queue state, retry execution, output quality, scientific acceptance, or capability promotion.
- mainline_eligibility: eligible because it closes the VASP fixture-policy path without adding an engine-local runner, queue, artifact store, or authorization system.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; retain fixture-local recovery planning only.

Completion standard:

- Recovery tests cover unconverged, stale static, missing artifact, and queue failure records.
- Every recoverable plan is review-only and blocks action pending the exact additional evidence and authorization required.
- Reference-state failure remains non-recoverable and science-blocked; no plan marks a result successful or dispatches a retry.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests/test_recovery_policy.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_vasp\src\chem_compute_vasp\recovery.py packages\chem_compute_vasp\tests\test_recovery_policy.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task copies restart inputs, starts a parser or runner against a workdir, queries or mutates a scheduler, accesses SSH/SLURM, writes durable state, adds a dependency, changes scientific defaults, accepts a claim, or promotes capability.

Completion record:

- Completed in `INIT-0245` with review-only `RecoveryPlan` classifications. No restart, recollection, requeue, remote access, real compute, claim release, or capability promotion was performed.

### TASK-0149 SYS-T0045 Gaussian preflight and runner submit package

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_gaussian/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0149`
- system_completion_task_id: `SYS-T0045`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0044` Gaussian input preview evidence and existing core `ExecutionPackage`, `RunnerSubmitRequest`, `MaterializedInputBundle`, and `ComputeAuthorization` contracts. Fail for input materialization, runner invocation, SSH/SLURM, remote mutation, real compute, stores, claim release, or promotion.
- closure_gate: before = Gaussian exposes only blocked local execution preview plus in-memory GJF rendering. After = preflight can reject incomplete input, approval, resource, expected-artifact, authorization, and stop-condition data before creating a typed core runner-submit request.
- mock_debt_gate: local DTO validation cannot prove real file existence, runner transport, scheduler submission, module/scratch readiness, collected artifacts, Gaussian execution, thermochemistry correctness, or scientific acceptance.
- mainline_eligibility: eligible because it consumes the completed renderer and closes the next explicit no-side-effect handoff to the shared runner port.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve a no-dispatch execution-package ceiling.

Completion standard:

- Preflight rejects missing final-input approval, missing `.gjf`, incomplete expected log/checkpoint artifacts, resource budget excess, stop-condition mismatch, or authorization scope mismatch.
- A complete no-side-effect request produces an `ExecutionPackage` and `RunnerSubmitRequest` that agree on task, runner profile, authorization, inputs, artifacts, and stop conditions.
- No function invokes a runner, writes inputs, creates a directory, calls SSH/SLURM, or reports scientific success.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_gaussian/tests/test_domain_chain_preview.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_gaussian\src\chem_compute_gaussian\preflight.py packages\chem_compute_gaussian\src\chem_compute_gaussian\__init__.py packages\chem_compute_gaussian\tests\test_domain_chain_preview.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task selects a method/profile, materializes inputs, calls a runner, submits or cancels a job, modifies remote state, writes a store, adds a dependency, releases a claim, creates a scientific conclusion, or promotes capability.

Completion record:

- Completed in `INIT-0247` with a typed, no-dispatch Gaussian handoff to the existing shared runner port. The package rejects incomplete input/approval/artifact/authorization/resource/stop-condition data; it neither invokes the runner nor materializes files.

### TASK-0150 SYS-T0046 Gaussian parser and thermochemistry

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_gaussian/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0150`
- system_completion_task_id: `SYS-T0046`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0045` no-dispatch runner handoff and existing core `ParsedResult`, `EvidenceRecord`, `ProvenanceEvent`, and gate contracts. Fail for artifact collection, production-workdir reads, remote mutation, real compute, scientific claim release, or promotion.
- closure_gate: before = parser extracted only coarse SCF/frequency/termination fields. After = realistic fixture logs produce route metadata, termination status, frequency and imaginary-mode data, thermochemistry corrections/sums, failure markers, and evidence metadata.
- mock_debt_gate: local fixtures cannot prove collected artifact integrity, full Gaussian output compatibility, Gaussian execution, thermochemistry correctness, reference-state coherence, accepted mechanism conclusions, or capability promotion.
- mainline_eligibility: eligible because the task fills the next Gaussian production-chain parser gap without invoking a runner, collecting files, or changing a scientific default.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve parser-replay and engineering-validation ceilings.

Completion standard:

- Parser tests cover normal termination, route metadata, frequencies, thermochemistry corrections, imaginary-mode count, and error termination.
- Parsed output binds thermochemistry and failure state into shared parsed-result, provenance, evidence, and gate records.
- Thermochemistry analysis exposes parsed data but remains blocked from scientific claims until real-compute, reference-state, citation, and release gates pass.
- No parser or analysis path collects files, invokes a runner, accesses SSH/SLURM, writes a store, or reports scientific success.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_gaussian/tests/test_parse_thermochemistry.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_gaussian/tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_gaussian\src\chem_compute_gaussian\parse.py packages\chem_compute_gaussian\src\chem_compute_gaussian\thermochemistry.py packages\chem_compute_gaussian\tests\test_parse_thermochemistry.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task adds a dependency, attempts a complete Gaussian I/O replacement, collects files, dispatches a runner, accesses SSH/SLURM, writes durable state, changes scientific defaults, accepts a scientific claim, or promotes capability.

Completion record:

- Completed in `INIT-0248` with standard-library fixture parsing plus existing toolkit parser reuse. Parsed thermochemistry and failure summaries remain engineering-validation evidence, with explicit no-real-compute and no-scientific-claim gates.

### TASK-0151 SYS-T0047 Gaussian recovery policy

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_gaussian/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0151`
- system_completion_task_id: `SYS-T0047`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0046` fixture parser evidence and existing core `FailureRecord`, `RecoveryPlan`, and `GateResult` contracts. Fail for actual retry, restart, artifact transfer, queue observation or mutation, remote access, real compute, durable writes, scientific claim release, or capability promotion.
- closure_gate: before = Gaussian recovery returned one generic review-required strategy for most failures. After = recovery classifies SCF, optimization, frequency, memory, walltime, malformed-output/parser, evidence-gap, and scientific validation failures into explicit retry-preparation, artifact-recollection, science-blocked, or manual-triage plans.
- mock_debt_gate: local failure records and fixture tests cannot prove real Gaussian restart quality, checkpoint integrity, artifact recollection, scheduler behavior, resource suitability, scientific acceptance, or capability promotion.
- mainline_eligibility: eligible because the task closes the Gaussian production-chain local recovery policy gap without invoking a runner, touching remote state, or changing a scientific default.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve fixture-local recovery-policy ceiling.

Completion standard:

- Recovery tests cover retryable SCF, optimization, frequency, memory, and walltime failures with explicit authorization and review blockers.
- Recovery tests cover malformed-output/parser failures as artifact-recollection work, not compute retry authority.
- Recovery tests cover non-retryable frequency-validation and evidence-gap failures as science-blocked or negative-result actions.
- No recovery plan executes retry, restart, file copy, artifact transfer, SSH/SLURM action, real compute, claim release, or promotion.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_gaussian\tests\test_recovery_policy.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_gaussian\tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_gaussian\src\chem_compute_gaussian\recovery.py packages\chem_compute_gaussian\tests\test_recovery_policy.py packages\chem_compute_gaussian\tests\test_domain_chain_preview.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_structured_files.py docs\execution\AGENT_SYSTEM_COMPLETION_QUEUE.json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task attempts actual restart/retry execution, checkpoint manipulation, artifact collection, remote access, queue inspection, SSH/SLURM mutation, dependency adoption, scientific-default changes, scientific acceptance, claim release, or capability promotion.

Completion record:

- Completed in `INIT-0249` with a local, review-only Gaussian recovery classifier. The policy proposes next actions and blockers only; it does not authorize or perform real recovery. `SYS-P011` is complete as a fixture/local production-chain slice, while authorized Gaussian real-compute validation remains queued under `SYS-T0080`.

### TASK-0152 SYS-T0049 MD system preparation

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_md/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0152`
- system_completion_task_id: `SYS-T0049`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0048` audit evidence and existing core `ScientificSystem`, `TopologyReviewPacket`, dry-run evidence, and gate contracts. Fail for hidden force-field, solvent, box, constraint, or method defaults; topology materialization; protocol compilation; runner invocation; remote mutation; real compute; durable writes; scientific claim release; or capability promotion.
- closure_gate: before = MD system preview carried a topology review and force-field ref, but did not require explicit method profile, topology/coordinate assets, solvent/box/constraint refs, validation receipts, or force-field compatibility evidence. After = request validation rejects missing topology evidence, force-field mismatches, and unsafe `auto/default` scientific refs while preview exposes all explicit preparation refs.
- mock_debt_gate: local dry-run request validation cannot prove real topology files, force-field parameter quality, solvent/box physical suitability, prepared coordinate integrity, backend compatibility, simulation stability, or capability promotion.
- mainline_eligibility: eligible because the task closes the MD system-preparation gate by requiring explicit upstream decisions without selecting scientific defaults or invoking MD tooling.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve dry-run and fixture-local ceilings.

Completion standard:

- System-preparation tests reject missing topology evidence.
- System-preparation tests reject force-field references not compatible with the topology review.
- System-preparation tests reject unsafe `auto/default` scientific refs for solvent, box, or constraints.
- Successful previews expose method profile, topology asset, coordinate asset, solvent model, box spec, constraint profile, and validation receipt refs while remaining non-simulation-ready and no-write.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_md\tests\test_domain_chain_preview.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_md\tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_md\src\chem_compute_md\system_prepare.py packages\chem_compute_md\tests\test_domain_chain_preview.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_structured_files.py docs\execution\AGENT_SYSTEM_COMPLETION_QUEUE.json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task chooses a force field, solvent, box, constraint, or ensemble default; adds an MD dependency; materializes topology or coordinate files; runs OpenMM/GROMACS/LAMMPS; accesses SSH/SLURM; writes stores; accepts a scientific claim; or promotes capability.

Completion record:

- Completed in `INIT-0250` with an explicit MD system-preparation gate. The preview can carry caller-supplied topology, coordinate, method-profile, force-field, solvent, box, constraint, and validation refs, but still cannot materialize systems, approve simulation readiness, run MD, release claims, or promote capability.

### TASK-0153 SYS-T0050 MD protocol and backend package

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_md/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0153`
- system_completion_task_id: `SYS-T0050`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0049` explicit system-preparation refs, existing MD backend preview, dry-run protocol preview, and P0 boundary contracts. Fail for final protocol approval, topology/protocol materialization, actual OpenMM/GROMACS/LAMMPS execution, runner dispatch, scheduler submit, remote mutation, durable writes, accepted diffusion claims, or capability promotion.
- closure_gate: before = MD protocol preview carried backend/ensemble/timestep/duration and blocked execution, but did not emit a deterministic backend runner-package preview with resource envelope, trajectory expectations, stop conditions, expected artifacts, or unsupported-combination blockers. After = backend preview exposes selected capability profile and runner profile refs, and protocol preview emits a blocked runner package only when backend, ensemble, runner profile, and trajectory formats are compatible.
- mock_debt_gate: local dry-run runner package cannot prove installed MD engines, topology/protocol files, scheduler transport, trajectory generation, artifact collection, diffusion statistics, scientific acceptance, or promotion.
- mainline_eligibility: eligible because the task closes the MD protocol/backend package handoff without adopting dependencies or performing side effects.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve dry-run and fixture-local ceilings.

Completion standard:

- Backend preview tests expose deterministic backend profile, runner profile, supported ensemble, trajectory format, and supported feature metadata.
- Backend preview tests reject candidate sets that cannot satisfy required protocol features.
- Protocol tests emit a blocked runner package preview with resource envelope, stop conditions, trajectory expectations, expected artifact roles, and collect/failure policies.
- Protocol tests reject unsupported backend/feature and backend/ensemble combinations without emitting a runner package.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_md\tests\test_backend_preview.py packages\chem_compute_md\tests\test_domain_chain_preview.py -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_md\tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_md\src\chem_compute_md\backend_select.py packages\chem_compute_md\src\chem_compute_md\protocol_compile.py packages\chem_compute_md\src\chem_compute_md\__init__.py packages\chem_compute_md\tests\test_backend_preview.py packages\chem_compute_md\tests\test_domain_chain_preview.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_structured_files.py docs\execution\AGENT_SYSTEM_COMPLETION_QUEUE.json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task adds an MD dependency, writes input files, approves final protocol or materialization, calls OpenMM/GROMACS/LAMMPS, accesses SSH/SLURM, submits a scheduler job, mutates remote state, writes stores, accepts a scientific claim, or promotes capability.

Completion record:

- Completed in `INIT-0251` with a deterministic, blocked MD backend runner-package preview. It carries resource envelope, stop conditions, trajectory expectations, expected artifacts, collect/failure policies, and unsupported-combination blockers, but it still cannot materialize files, dispatch a runner, submit a scheduler job, certify trajectories, release diffusion claims, or promote capability.

### TASK-0154 SYS-T0051 MD trajectory ingest and analysis

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_md/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0154`
- system_completion_task_id: `SYS-T0051`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0050` expected trajectory/artifact refs, existing parser-replay evidence contracts, and current MD fixture metrics. Fail for real trajectory parsing, production workdir reads, MD backend execution, artifact collection, scientific diffusion acceptance, claim release, or capability promotion.
- closure_gate: before = trajectory indexing carried a parsed fixture payload and evidence record, but did not bind metric units or metric-level evidence refs and did not block unsupported unit systems. After = fixture metrics expose unit bindings, metric-to-artifact evidence refs, provenance metric keys, evidence metadata, and analysis summary unit/evidence metadata; unsupported unit systems block the trajectory quality gate and analysis.
- mock_debt_gate: parser-replay metrics cannot prove real trajectory integrity, statistical sampling, PBC unwrapping, reference-state suitability, method-profile correctness, or scientific acceptance.
- mainline_eligibility: eligible because the task closes fixture trajectory ingest/evidence binding without calling MD engines or changing scientific defaults.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve parser-replay and engineering-validation ceilings.

Completion standard:

- Trajectory fixture tests validate metric values and units.
- Trajectory fixture tests bind each metric to the source artifact evidence ref.
- Evidence and provenance records carry unit system, metric unit bindings, metric evidence refs, and sorted metric keys.
- Unknown unit systems block the trajectory quality gate and analysis readiness.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_md\tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_md\src\chem_compute_md\trajectory_index.py packages\chem_compute_md\src\chem_compute_md\analyze.py packages\chem_compute_md\tests\test_domain_chain_preview.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_structured_files.py docs\execution\AGENT_SYSTEM_COMPLETION_QUEUE.json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task reads production trajectories, adds MDAnalysis/MDTraj or another dependency, launches an MD backend, collects artifacts from real runs, accepts diffusion science, releases claims, or promotes capability.

Completion record:

- Completed in `INIT-0252` with fixture trajectory metrics unit/evidence binding. The analysis surface carries units and metric evidence refs and blocks unknown units, but it still cannot certify real trajectory quality, diffusion statistics, or scientific claims.

### TASK-0155 SYS-T0052 MD recovery policy

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/06_ENGINE_PLUGIN_CONTRACT.md`
- `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `packages/chem_compute_md/AGENTS.md`

Task readiness note:

- repo_task_id: `TASK-0155`
- system_completion_task_id: `SYS-T0052`
- task_execution_status: `completed_task`
- dependency_gate: pass for consuming `SYS-T0051` parser-replay analysis blockers and existing core `FailureRecord`/`RecoveryPlan`/`GateResult` contracts. Fail for actual restart/retry execution, artifact recollection, scheduler/runner calls, remote mutation, real compute, accepted scientific recovery, claim release, or capability promotion.
- closure_gate: before = MD recovery used broad sampling/stability/topology/operator branches and did not distinguish missing trajectory artifact recollection, backend launch failures, or non-retryable analysis failures. After = recovery tests classify unstable simulations, missing trajectory artifacts, backend failures, analysis failures, topology/parameter failures, and unknown failures into distinct blocked recovery or negative-result actions.
- mock_debt_gate: local failure classification cannot prove real queue state, backend log content, artifact recollection, restart success, or scientific validity.
- mainline_eligibility: eligible because the task closes local recovery-policy classification without side effects.
- allowed_action_mode: `implementation_allowed` (completed)
- capability_promotion_target: no promotion; preserve review-only recovery ceilings.

Completion standard:

- Recovery tests cover retryable stability failures.
- Recovery tests cover missing trajectory artifact recollection.
- Recovery tests cover backend launch/runner failures.
- Recovery tests cover non-retryable analysis failures and negative-result routing.
- Recovery tests preserve topology/parameter blockers and unknown failure operator review.

Verification:

- RED then GREEN: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_md\tests -q`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check packages\chem_compute_md\src\chem_compute_md\recovery.py packages\chem_compute_md\tests\test_recovery_policy.py packages\chem_compute_md\tests\test_domain_chain_preview.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_structured_files.py docs\execution\AGENT_SYSTEM_COMPLETION_QUEUE.json`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop and split if the task performs restart/retry execution, recollects artifacts, queries/mutates runners or schedulers, accesses SSH/SLURM, writes stores, marks recovered science accepted, releases claims, or promotes capability.

Completion record:

- Completed in `INIT-0253` with a review-only MD recovery classifier. The policy proposes retry preparation, artifact recollection, analysis rework or negative-result handling, system-preparation blockers, and operator triage, but it does not perform any recovery side effect.

### TASK-0137 MCP real-run Gaussian preflight remote-environment gate

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router Gaussian preflight lifecycle repair after `TASK-0136`.
- Dependency gate: pass for reusing the existing Gaussian submit-readiness tool, existing remote Gaussian module/scratch probe tools, authorization-ticket shape, and real-run preflight facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run Gaussian preflight lifecycle by blocking remote environment checks without an authorization ticket and combining submit-readiness, module probe, and scratch readiness before reporting preflight `ok`.
- Mock/dry-run debt gate: local monkeypatched remote-environment probes, no-delegation blocker test, and installed-router smoke only; this does not replace authorization ticket semantic validation, authorized real module/scratch validation, result qualification, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_preflight` still plans Gaussian preflight checks without side effects when `execute=false`.
- `chem_compute_real_run_preflight` returns `BLOCK` with `authorization_ticket_required` and no delegation when execute-mode Gaussian remote preflight lacks a ticket.
- Authorized Gaussian remote preflight delegates to submit readiness plus module and scratch checks, and reports remote environment `PASS` only when both remote checks pass.
- Preflight remains separate from submit authorization, final input approval, claim release, and scientific success.
- Installed Codex MCP runtime is synchronized and proves the same no-ticket Gaussian preflight blocker behavior.

Verification:

- RED/GREEN focused router Gaussian preflight remote-environment authorization test.
- Adjacent preflight/submit/lifecycle selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for Gaussian preflight no-ticket blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0137 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0140 MCP real-run Gaussian plan qualification step

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router lifecycle-plan repair after `TASK-0139`.
- Dependency gate: pass for reusing the existing router real-run plan, Gaussian gate tools, real-compute runbook boundary rules, and no-promotion fields; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the operator-facing Gaussian lifecycle plan by forcing the plan to show result qualification after parsing and before execution recording.
- Mock/dry-run debt gate: MCP subprocess plan tests and installed-router smoke only; this does not replace authorized real compute, parser evidence on real outputs, result qualification on real outputs, evidence packet construction, or capability promotion.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_plan` for Gaussian lists `result_qualification` after `parse` and before `execution_record`.
- The qualification step points at the existing Gaussian gate surface and states that normal termination/parser success are separate from scientific gate status.
- VASP plan ordering and no-promotion boundary fields remain unchanged.
- No remote read, remote scheduler submission, artifact transfer, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion is added.

Verification:

- RED/GREEN focused router Gaussian real-run plan test.
- Adjacent real-run plan selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for Gaussian real-run plan ordering.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0140 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0139 MCP real-run execution-record evidence gate

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router execution-record lifecycle repair after `TASK-0138`.
- Dependency gate: pass for reusing the existing router lifecycle boundary payloads, authorization execution-record tool, and no-promotion fields; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run record lifecycle by blocking execute-mode execution records until scheduler job id, artifact ids, and outcome or return-code evidence are present.
- Mock/dry-run debt gate: local record-file fixture, no-write blocker test, and installed-router smoke only; this does not replace authorized real compute recording, compute-run registry completeness, artifact-store ingestion, scientific evidence release, or capability promotion.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_record` still plans execution recording without side effects when `execute=false`.
- Execute-mode record requests with no scheduler job id, no artifact ids, or no outcome/return-code evidence return `BLOCK` before writing any execution record.
- Successful execution records preserve job id, artifact ids, outcome summary, resource summary, and existing no-claim boundary fields.
- Execution records remain separate from remote scheduler mutation, artifact-store ingestion, evidence packet construction, claim release, and scientific success.
- Installed Codex MCP runtime is synchronized and proves the same missing-evidence record blocker behavior.

Verification:

- RED/GREEN focused router execution-record missing-evidence no-write test.
- Adjacent record/cancel selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py tools\mcp\servers\authorization.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for execution-record missing-evidence blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0139 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0138 MCP real-run qualification input-evidence gate

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router result-qualification lifecycle repair after `TASK-0137`.
- Dependency gate: pass for reusing the existing router lifecycle boundary payloads, existing VASP/Gaussian qualification gates, existing parse/collect boundary shape, and no-promotion payload fields; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run qualification lifecycle by blocking execute-mode result qualification until collected output evidence, parsed result evidence, bounded log/path input, or explicit gate input is present.
- Mock/dry-run debt gate: local no-delegation blocker test and installed-router smoke only; this does not replace collected artifact manifests, parser evidence packets, authorized real result collection, scientific evidence release, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_qualify` still plans qualification without side effects when `execute=false`.
- Execute-mode Gaussian qualification with no result evidence returns `BLOCK` before delegating to Gaussian gates.
- Execute-mode VASP qualification continues to allow the existing workdir-based VASP acceptance path, while empty qualification requests require result evidence.
- Qualification remains separate from parser success, scheduler completion, evidence packet construction, claim release, and scientific success.
- Installed Codex MCP runtime is synchronized and proves the same no-result-evidence blocker behavior.

Verification:

- RED/GREEN focused router qualification missing-evidence no-delegation test.
- Adjacent qualification/lifecycle selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for Gaussian qualification missing-evidence blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0138 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0136 MCP real-run VASP preflight remote-read authorization blocker

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router preflight-lifecycle repair after `TASK-0135`.
- Dependency gate: pass for reusing the existing VASP preflight tool, authorization-ticket shape, and real-run preflight facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run preflight lifecycle by blocking VASP non-fixture remote preflight reads without an authorization ticket before the router delegates to the VASP preflight tool.
- Mock/dry-run debt gate: local fixture, no-delegation blocker test, and installed-router smoke only; this does not replace authorization ticket semantic validation, authorized real remote preflight, result qualification, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_preflight` still plans preflight checks without side effects when `execute=false`.
- `chem_compute_real_run_preflight` still allows fixture-backed VASP preflight tests without a ticket.
- `chem_compute_real_run_preflight` returns `BLOCK` with `authorization_ticket_required` and no delegation when execute-mode VASP preflight would require non-fixture remote reads without a ticket.
- Installed Codex MCP runtime is synchronized and proves the same no-ticket preflight blocker behavior.

Verification:

- RED/GREEN focused router VASP preflight no-ticket delegation test.
- Adjacent preflight/submit/lifecycle selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for VASP preflight no-ticket blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0136 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0135 MCP real-run submit no-ticket pre-delegation blocker

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router submit-lifecycle repair after `TASK-0134`.
- Dependency gate: pass for reusing the existing VASP/Gaussian submit tools, authorization-ticket shape, and real-run submit facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run submit lifecycle by blocking VASP/Gaussian submit execution without an authorization ticket before the router delegates to submit tools.
- Mock/dry-run debt gate: local fixture, no-delegation blocker test, and installed-router smoke only; this does not replace authorization ticket semantic validation, real scheduler submission, result qualification, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_submit` still plans submit checks without side effects when `execute=false`.
- `chem_compute_real_run_submit` returns `BLOCK` with `authorization_ticket_required` and no delegation when execute-mode VASP/Gaussian submit lacks a ticket.
- Missing explicit submit authorization ticket paths still return a clear blocker before submit tools are called.
- Submit target failed/error/rejected results still propagate as outer `BLOCK` when a test authorization ticket is supplied.
- Installed Codex MCP runtime is synchronized and proves the same no-ticket blocker behavior.

Verification:

- RED/GREEN focused router submit no-ticket delegation test.
- Adjacent preflight/submit/lifecycle selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for Gaussian submit no-ticket blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0135 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0134 MCP real-run status remote-read authorization blocker

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router status-lifecycle repair after `TASK-0133`.
- Dependency gate: pass for reusing the existing scheduler/progress status tools, authorization-ticket shape, and real-run status facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run status lifecycle by blocking remote scheduler/progress reads without an authorization ticket before the router delegates to remote status tools.
- Mock/dry-run debt gate: local fixture, no-delegation blocker test, and installed-router smoke only; this does not replace authorization ticket semantic validation, authorized real remote monitoring, result qualification, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_status` still plans status checks without side effects when `execute=false`.
- Fixture-backed VASP/Gaussian status tests still exercise scheduler/progress parsing without requiring a real remote authorization ticket.
- `chem_compute_real_run_status` returns `BLOCK` with `authorization_ticket_required` and no delegation when an execute-mode remote status read lacks a ticket.
- Missing explicit status authorization ticket paths return a clear blocker before remote status tools are called.
- Installed Codex MCP runtime is synchronized and proves the same no-ticket blocker behavior.

Verification:

- RED/GREEN focused router status no-ticket delegation test.
- Adjacent real-run status/lifecycle selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for VASP status no-ticket blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0134 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0123 MCP real-run collect missing-output blockers

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP remote-transfer and router lifecycle repair after `TASK-0122`.
- Dependency gate: pass for reusing the existing Gaussian collector and real-run lifecycle wrapper; fail for real compute, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run collect lifecycle by ensuring missing local source directories or zero collected outputs cannot be reported as a successful collect.
- Mock/dry-run debt gate: local fixture and installed-router smoke only; this does not replace authorized remote transfer, remote artifact verification, parser quality gates, or evidence packet construction.
- Allowed action mode: `repair_allowed`.

Completion standard:

- Gaussian local collect returns `BLOCK` when the requested source directory is missing.
- Gaussian local collect returns `BLOCK` when no requested/default output files are collected.
- The real-run collect facade propagates the delegated collect blocker as an outer `BLOCK`.
- Successful local fixture collection still returns `ok` with a manifest, and promotion/publication flags remain false.
- Installed Codex MCP runtime is synchronized and proves the same missing-source blocker behavior.

Verification:

- RED/GREEN focused remote-transfer collect test.
- RED/GREEN focused router lifecycle collect test.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_remote.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for Gaussian local collect success and missing-source blocker.
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0124 MCP real-run record authorization path blocker

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router lifecycle repair after `TASK-0123`.
- Dependency gate: pass for reusing the existing authorization record tool and real-run record facade; fail for real compute, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run record lifecycle by requiring an existing authorization ticket file before an explicit record write.
- Mock/dry-run debt gate: local fixture and installed-router smoke only; this does not replace authorization ticket semantic validation, compute-run registry persistence, evidence packet construction, or authorized remote execution.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_record` still plans without side effects when `execute` is absent or false.
- `chem_compute_real_run_record` writes a local execution record only when required fields and an existing ticket path are supplied with `execute=true`.
- `chem_compute_real_run_record` returns `BLOCK` with `authorization_ticket_path_missing` and no record side effect when the ticket path is missing.
- Record outputs remain non-claim evidence, publication readiness remains false, and no remote/scheduler side effects are executed.
- Installed Codex MCP runtime is synchronized and proves the same success/blocker behavior.

Verification:

- RED/GREEN focused router record/cancel test.
- Adjacent lifecycle selector for record/cancel plus lifecycle facade tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for record success and missing-ticket blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0130 MCP real-run collect failed-result side-effect boundary

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router collect-lifecycle repair after `TASK-0129`.
- Dependency gate: pass for reusing existing VASP/Gaussian collect tools and the real-run collect facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run collect lifecycle by keeping remote-transfer and side-effect flags false when the delegated collect tool returns a failed/error target result.
- Mock/dry-run debt gate: local fixture, monkeypatched failed collect target result, and installed-router smoke only; this does not replace authorized real remote transfer, artifact-store ingestion, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_collect` returns `BLOCK` when the delegated collect tool returns a failed/error target result.
- Failed collect target results keep `remote_artifact_transfer_executed=false`.
- Failed collect target results keep `side_effects_executed=false`.
- Failed collect target results keep `artifact_promotion_performed=false`.
- Installed Codex MCP runtime is synchronized and proves the same blocker behavior.

Verification:

- RED/GREEN focused router collect failed-target-result test.
- Adjacent collect/lifecycle selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for VASP collect failed-target-result side-effect flags.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0130 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0143 MCP remote authorization semantic ticket scope hardening

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/16_OBSERVABILITY_AND_OPERATIONS.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/CAPABILITY_REGISTRY.md`
- `docs/execution/COMPUTE_RUN_REGISTRY.md`
- `docs/execution/RISK_REGISTER.md`
- `packages/chem_compute_core/AGENTS.md`
- `C:\Users\yangz\.codex\attachments\81362330-41d6-44f8-8301-b81cdf79ec0f\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\03_执行与数据\06_授权票据_审批记录_副作用字段规范.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-CORE-002-authorization-ticket.md`

Readiness note:

- Task type: `L2_capability_slice` for authorization/security behavior hardening on an existing MCP side-effect path; batch mode is not used because authorization behavior changes must be isolated.
- Dependency gate: pass for reusing existing Chem Compute MCP authorization tickets, router lifecycle blockers, VASP submit authorization hooks, and `authorization_check_ticket` command/target semantics; fail for real compute, remote mutation in tests, new scheduler or transfer frameworks, persistent authorization stores, artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the remote side-effect authorization closure path from ticket-presence/expiry checks to semantic ticket-scope checks before remote VASP staging, collection, and scheduler submission can proceed.
- Mock/dry-run debt gate: local fixture tickets, monkeypatched remote calls, and installed-router smoke only; this does not replace authorized real cluster validation, persistent ticket storage, full product artifact scope resolution, cleanup/cancel accounting, or compute-run registry persistence.
- Mainline eligibility: yes; this reduces `RISK-0133` and closes a real MCP acceptance gap exposed by `TASK-0142`.
- Allowed action mode: `repair_allowed`.
- Capability promotion target: no promotion; developer/operator MCP gate evidence only.

Completion standard:

- File-backed remote authorization blocks when requested target does not match the ticket target.
- File-backed remote authorization blocks when requested command/action is outside ticket `allowed_commands`.
- File-backed remote authorization blocks when requested remote workdir is outside the ticket's declared command/path/stop-condition scope.
- File-backed VASP submit authorization blocks when requested target, scheduler command, workdir/path scope, walltime, or node/resource intent exceeds the ticket scope.
- Positive fixture tickets that include target, command, path, resource/walltime, expected artifacts, and stop condition still authorize the intended local fixture path.
- Inline ticket compatibility remains limited to existing fixture/dry-run tests and must not be described as production authorization semantics.

Verification:

- RED/GREEN focused remote authorization semantic tests.
- RED/GREEN focused VASP submit authorization semantic tests.
- Adjacent remote/VASP MCP selectors.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py tools\mcp\servers\authorization.py tools\mcp\servers\vasp.py packages\chem_compute_core\tests\test_project_mcp_remote.py packages\chem_compute_core\tests\test_project_mcp_vasp_inputs.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for denied semantic mismatch and allowed fixture ticket.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0143 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, scientific success promotion, or destructive cleanup.

### TASK-0144 MCP Slurm sbatch workdir wrapper repair

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/16_OBSERVABILITY_AND_OPERATIONS.md`
- `docs/execution/COMPUTE_RUN_REGISTRY.md`
- `packages/chem_compute_core/AGENTS.md`
- `C:\Users\yangz\.codex\attachments\81362330-41d6-44f8-8301-b81cdf79ec0f\goal-objective.md`
- `D:\SYSTEM\Desktop\co_koh_benzaldehyde_mcp_issues_20260708.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP scheduler wrapper bug exposed by real Slurm submissions.
- Dependency gate: pass for reusing existing Chem Compute MCP authorization, remote scheduler, remote shell, VASP/Gaussian submit wrappers, and Slurm job-detail parsing; fail for scientific input changes, new scheduler frameworks, product artifact stores, final input approval, claim release, scientific acceptance, or capability promotion.
- Closure gate: all generic MCP Slurm submit paths either run with a target workdir via `--chdir`/`-D`/safe `cd ... && sbatch`, or block before scheduler mutation; submitted jobs are verified with `scontrol show job -o`.
- Mock/dry-run debt gate: unit tests cover wrapper planning, blocking, verification, and failed-job classification. Authorized yzw-cluster wrapper smoke covers Gaussian and MD/GROMACS module-probe scripts only; it does not prove scientific Gaussian/MD closure.
- Mainline eligibility: yes; this closes a submission-wrapper failure mode that caused jobs `41243/41244/41245` to run with `WorkDir=/home/gengzi`.
- Allowed action mode: `repair_allowed`.
- Capability promotion target: no promotion; developer/operator MCP wrapper evidence only.

Completion standard:

- `remote_scheduler` injects `--chdir=<workdir>` for `sbatch` when missing and a workdir can be inferred or supplied.
- `remote_scheduler` returns `job_id`, `workdir`, `submission_wrapper`, and post-submit `scheduler_workdir_verification`.
- `remote_run_shell` blocks bare `sbatch /path/to/submit.sh` and unsafe `cd workdir; sbatch` patterns unless a safe workdir mechanism is explicit.
- `remote_job_detail` marks Slurm records whose `Command` points to a submit script under one directory but `WorkDir` or stdio point elsewhere as `submission_wrapper_failure`.
- Real wrapper smoke covers at least one non-VASP path; Gaussian and MD/GROMACS wrapper probes must verify `WorkDir`, `Command`, `StdOut`, and `StdErr` under the target workdir.

Verification:

- RED/GREEN focused remote scheduler wrapper tests.
- VASP dedicated `--chdir` submit-script regression test.
- Authorized MCP-only yzw-cluster wrapper smoke for Gaussian job `41255` and MD/GROMACS job `41256`.
- Authorized MCP-only cancellation of wrapper smoke jobs `41255` and `41256`.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py tools\mcp\servers\remote_cluster.py packages\chem_compute_core\tests\test_project_mcp_remote.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m py_compile tools\mcp\chem_mcp_server.py tools\mcp\servers\remote_cluster.py packages\chem_compute_core\tests\test_project_mcp_remote.py`
- `git diff --check`

Risk gate:

- Stop if the repair requires changing VASP/Gaussian/MD scientific inputs, deleting remote artifacts, cleaning scratch, cancelling non-probe jobs, promoting scientific success, or bypassing MCP for real side effects.

### TASK-0129 MCP real-run preflight and submit failed-result blockers

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router preflight/submit lifecycle repair after `TASK-0128`.
- Dependency gate: pass for reusing existing VASP/Gaussian preflight/submit tools and the real-run lifecycle facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run preflight and submit lifecycle by treating target-tool `ERROR`, `FAILED`, or `REJECTED` statuses as hard outer blockers instead of relying only on target tool-call success.
- Mock/dry-run debt gate: local fixture, monkeypatched failed target result, and installed-router smoke only; this does not replace authorized real submit, final input approval, result qualification, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_preflight` returns `BLOCK` when the delegated preflight tool returns a failed/error/rejected target result.
- `chem_compute_real_run_submit` returns `BLOCK` when the delegated submit tool returns a failed/error/rejected target result.
- Submit-side side-effect flags remain false unless the delegated submit result is an actual submitted status.
- Parser/scheduler/tool success remains separate from scientific success.
- Installed Codex MCP runtime is synchronized and proves the same blocker behavior.

Verification:

- RED/GREEN focused router preflight/submit failed-result test.
- Adjacent preflight/submit, status, and lifecycle selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for VASP preflight/submit failed-target-result blockers.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0129 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0128 MCP real-run status target-tool exception blocker

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router status-lifecycle repair after `TASK-0127`.
- Dependency gate: pass for reusing existing scheduler/progress status tools and the real-run status facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run status lifecycle by converting scheduler/progress target-tool exceptions into outer `BLOCK` status instead of treating them as ordinary missing evidence.
- Mock/dry-run debt gate: local fixture, monkeypatched exception, and installed-router smoke only; this does not replace authorized remote monitoring, real log/progress inspection on a cluster, result qualification, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_status` still reports complete scheduler-plus-progress evidence as passing monitoring evidence.
- `chem_compute_real_run_status` still reports scheduler-only evidence as `REVIEW`.
- `chem_compute_real_run_status` returns `BLOCK` when a delegated scheduler or engine-progress tool fails or raises an exception.
- Target-tool failure blockers are surfaced in the outer status result, while scheduler completion remains separate from scientific success.
- Installed Codex MCP runtime is synchronized and proves the same blocker behavior.

Verification:

- RED/GREEN focused router status exception test.
- Adjacent real-run status/lifecycle selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for VASP status progress-tool exception blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id TASK-0128 --skip-code-graph-update --skip-serena-refresh --include-git-status`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0127 MCP real-run collect authorization path blocker

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router collect-lifecycle repair after `TASK-0126`.
- Dependency gate: pass for reusing existing VASP/Gaussian remote collection tools and the real-run collect facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run collect lifecycle by requiring an existing authorization ticket file before an explicit VASP/Gaussian remote collection request can reach remote artifact transfer tools.
- Mock/dry-run debt gate: local fixture and installed-router smoke only; this does not replace authorization ticket semantic validation, real remote transfer, artifact-store ingestion, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_collect` still plans or dry-runs collection without remote transfer side effects where appropriate.
- `chem_compute_real_run_collect` keeps missing inline authorization as a collect blocker when no ticket is supplied for remote transfer.
- `chem_compute_real_run_collect` returns `BLOCK` with `authorization_ticket_path_missing` and no remote artifact transfer when an explicit ticket path is missing.
- Installed Codex MCP runtime is synchronized and proves the same blocker behavior for VASP and Gaussian.

Verification:

- RED/GREEN focused router lifecycle collect test.
- Adjacent lifecycle/collect selector.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for VASP/Gaussian collect missing-ticket blockers.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0126 MCP real-run submit authorization path blocker

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router submit-lifecycle repair after `TASK-0125`.
- Dependency gate: pass for reusing existing VASP/Gaussian submit tools and the real-run submit facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run submit lifecycle by requiring an existing authorization ticket file before an explicit VASP/Gaussian submit request can reach scheduler submit tools.
- Mock/dry-run debt gate: local fixture and installed-router smoke only; this does not replace authorization ticket semantic validation, real scheduler submission, remote staging, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_submit` still plans VASP/Gaussian submission without side effects when `execute` is absent or false.
- `chem_compute_real_run_submit` keeps missing inline authorization as a delegated submit blocker when no ticket is supplied.
- `chem_compute_real_run_submit` returns `BLOCK` with `authorization_ticket_path_missing` and no scheduler submit when an explicit ticket path is missing.
- Installed Codex MCP runtime is synchronized and proves the same blocker behavior.

Verification:

- RED/GREEN focused router preflight/submit test.
- Adjacent lifecycle selector for preflight/submit plus lifecycle facade tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for submit missing-ticket blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0125 MCP real-run cancel authorization path blocker

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router lifecycle repair after `TASK-0124`.
- Dependency gate: pass for reusing the existing Gaussian cancel tool and real-run cancel facade; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Closure gate: improves the real-run cancel lifecycle by requiring an existing authorization ticket file before an explicit cancel request can reach the remote scheduler mutation tool.
- Mock/dry-run debt gate: local fixture and installed-router smoke only; this does not replace authorization ticket semantic validation, real scheduler cancellation, cleanup accounting, or compute-run registry persistence.
- Allowed action mode: `repair_allowed`.

Completion standard:

- `chem_compute_real_run_cancel` still plans Gaussian cancellation without side effects when `execute` is absent or false.
- `chem_compute_real_run_cancel` returns the existing authorization-required blocker when no ticket is supplied.
- `chem_compute_real_run_cancel` returns `BLOCK` with `authorization_ticket_path_missing` and no remote scheduler mutation when an explicit ticket path is missing.
- VASP cancel remains a standard MCP acceptance gap until a registered VASP cancel tool exists.
- Installed Codex MCP runtime is synchronized and proves the same planned/blocker behavior.

Verification:

- RED/GREEN focused router record/cancel test.
- Adjacent lifecycle selector for record/cancel plus lifecycle facade tests.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for cancel plan and missing-ticket blocker.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.

### TASK-0122 MCP real-run parse input and exception blockers

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `tools/mcp/README.md`
- `C:\Users\yangz\.codex\attachments\3ebe305e-6412-4ce0-b26a-b3ae416ef231\goal-objective.md`
- `D:\SYSTEM\Desktop\ChemCompute_MCP_GitHub_References\ChemCompute_MCP_Optimization_Analysis.md`

Readiness note:

- Task type: `L1_repair` for a focused MCP router repair after `TASK-0121`.
- Dependency gate: pass for reusing existing parser routes and router lifecycle responses; fail for real compute, artifact/evidence stores, final input approval, claim release, or capability promotion.
- Closure gate: improves the real-run parse lifecycle by replacing handler crashes and missing-input ambiguity with structured `BLOCK` responses.
- Mock/dry-run debt gate: local fixture and installed-router smoke only; this does not replace authorized remote artifact collection, full parser quality gates, or evidence packet construction.
- Allowed action mode: `repair_allowed`.

Completion standard:

- Gaussian parse without `path` or `log_text` returns `BLOCK` with a parse-input gap instead of raising an exception.
- VASP parse without `path` returns `BLOCK` with a parse-input gap.
- Delegated parser exceptions return structured `BLOCK` with target exception details and non-promotion flags.
- Installed Codex MCP runtime is synchronized and proves the same blocker behavior.

Verification:

- RED/GREEN focused router lifecycle parse test.
- Direct source smoke for Gaussian missing input, VASP missing input, and VASP missing file exception.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m ruff check tools\mcp\chem_mcp_server.py packages\chem_compute_core\tests\test_project_mcp_router.py`
- `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall tools\mcp`
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\mcp\install_local_codex_mcp.ps1 -RepoRoot D:\SYSTEM\Desktop\chem_compute_codex_workspace -UpdateConfig -ConfigProfile router`
- Installed runtime direct-call smoke for parse blockers.
- `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py`
- `git diff --check`

Risk gate:

- Stop if the repair requires SSH, SLURM, remote mutation, real VASP/Gaussian execution, final input approval, persistent artifact/ref stores, evidence packet construction, claim release, or scientific success promotion.
| TASK-0215 | Local VASP modeling adapters: slabs, adsorption, transforms, and NEB interpolation | codex | completed | L2_capability_slice | Decision-bound, hash-addressed local candidate generation using ASE/pymatgen adapters; no remote or real compute | no real compute; in-memory fixtures only; no scheduler, artifact store, object-store, authorization write, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. Added `chem_compute_vasp.modeling` DTOs and adapters for slab/vacuum, adsorption sites and placement, supercells, and NEB interpolation. Outputs remain `engineering_validation` candidates and do not prove scientific correctness or production readiness. Readiness: `docs/execution/readiness/TASK-0215.md`. |
| TASK-0216 | Surface termination, adsorption coverage, and defect geometry candidates | codex | completed | L2_capability_slice | Enumerate all pymatgen slab terminations, bounded supercell/site coverage combinations with StructureMatcher deduplication, and vacancy/substitution geometry candidates | no real compute; in-memory fixtures only; no scheduler, artifact store, object-store, authorization write, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. Retains termination metadata, bounded coverage metadata, candidate hashes, and defect warnings. Does not implement chemical potentials, charge corrections, formation energies, collision/orientation gates, or scientific qualification. Readiness: `docs/execution/readiness/TASK-0216.md`. |
| TASK-0217 | Phonopy displacement and elastic strain candidate preparation | codex | completed | L2_capability_slice | Add phonopy-backed displacement supercells and NumPy elastic strain candidates behind decision-bound DTOs | local dependency installation and in-memory fixtures only; no VASP, scheduler, remote, artifact store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. `phonopy` 2.48.0 generated displacement candidates; elastic strain candidates are prepared for later stress fitting. Scientific phonon/elastic conclusions remain blocked. Readiness: `docs/execution/readiness/TASK-0217.md`. |
| TASK-0218 | Defect formation-energy contract and evidence gates | codex | completed | L2_capability_slice | Compute neutral/charged formation-energy candidates only when chemical potentials, reference states, Fermi/VBM values, and correction evidence are present | no real compute; in-memory energy fixtures only; no scheduler, artifact store, object-store, authorization write, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, CAPABILITY_REGISTRY | Completed as local engineering validation. Formula output is hash-bound and explicitly warns that convergence, chemical-potential stability, finite-size correction, and independent review remain required. Readiness: `docs/execution/readiness/TASK-0218.md`. |
| TASK-0219 | ASE calculator registry, geometry preoptimization, and candidate ranking | codex | completed | L2_capability_slice | Require registered calculator identity/version for local ASE optimization and expose deterministic screening ranking; register optional ML/search extras | local ASE calculator fixture only; no remote, scheduler, artifact store, ML training, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. ASE 3.29.0 BFGS path and fail-closed calculator registry validated; CHGNet/MACE/MatGL/pyxtal remain optional and uninstalled. Readiness: `docs/execution/readiness/TASK-0219.md`. |
| TASK-0220 | Bounded pyxtal crystal candidate search | codex | completed | L2_capability_slice | Generate seeded, bounded pyxtal candidates with decision binding and StructureMatcher deduplication | local pyxtal/setuptools installation and in-memory fixtures only; no VASP, scheduler, remote, artifact store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. `pyxtal 0.6.7` works after pinning managed `setuptools 80.10.2`; pyxtal emits a deprecated `pkg_resources` warning. Candidates require preoptimization and VASP re-evaluation. Readiness: `docs/execution/readiness/TASK-0220.md`. |
| TASK-0221 | Integrate pymatgen-analysis-defects vacancy/substitution generators | codex | completed | L2_capability_slice | Use official defect generators for local geometry candidates with versioned metadata and fail-closed fallback | local dependency installation and in-memory fixtures only; no VASP, scheduler, remote, artifact store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. `pymatgen-analysis-defects 2026.3.20` generator APIs are used for vacancy/substitution; formation energies and charge corrections remain separate. Readiness: `docs/execution/readiness/TASK-0221.md`. |
| TASK-0222 | Local ASE NEB path optimization candidates | codex | completed | L2_capability_slice | Add explicit-calculator ASE NEB path optimization after deterministic endpoint interpolation, with independent calculator instances and engineering-only metadata | local ASE calculator fixtures and in-memory candidates only; no VASP, scheduler, remote, artifact store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. `ase.mep.NEB` plus `ase.optimize.BFGS` emits hash-addressed intermediate candidates, requires an explicit calculator, and isolates one calculator per image. It does not establish a transition state, barrier, force convergence under VASP, or scientific qualification. Readiness: `docs/execution/readiness/TASK-0222.md`. |
| TASK-0223 | Phonopy force-set analysis and phonon thermodynamic candidates | codex | completed | L2_capability_slice | Consume a decision-bound force set for generated displacement supercells and emit q-point frequencies, imaginary-mode counts, and explicitly unit-labeled thermal properties | synthetic or locally supplied force sets only; no VASP force run, scheduler, remote, artifact store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. The phonopy analysis boundary validates force/image/atom shapes against the generated displacement dataset, retains q-point weights and units, and remains `engineering_validation` until authorized force evidence and independent review exist. Readiness: `docs/execution/readiness/TASK-0223.md`. |
| TASK-0224 | Pymatgen elastic stress-strain fitting candidates | codex | completed | L2_capability_slice | Consume six or more independent strain/stress pairs and emit a unit-labeled elastic stiffness matrix, moduli, and fit residual | synthetic or locally supplied stress sets only; no VASP stress run, scheduler, remote, artifact store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. The pymatgen `ElasticTensor.from_pseudoinverse` boundary enforces rank, shape, symmetry, unit, and decision checks; results remain `engineering_validation` until authorized stress evidence, convergence, and stability review exist. Readiness: `docs/execution/readiness/TASK-0224.md`. |
| TASK-0225 | Adsorption collision gates and surface-area coverage metadata | codex | completed | L2_capability_slice | Add periodic minimum-distance rejection and explicit surface-area/adsorbate-density metadata to pymatgen adsorption candidates | in-memory local structures only; no remote, scheduler, artifact store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. Adsorbate placement now rejects periodic minimum-distance violations and records coverage site count, surface area, adsorbates per nm2, and threshold metadata. Orientation, relaxation, thermodynamics, and promotion remain blocked. Readiness: `docs/execution/readiness/TASK-0225.md`. |
| TASK-0226 | Explicit defect charge-state candidate enumeration | codex | completed | L2_capability_slice | Expand vacancy/substitution geometry candidates across an explicit bounded charge-state policy with charge metadata and deterministic identifiers | in-memory local structures only; no VASP charged run, scheduler, remote, artifact store, claim, or promotion | TASK_REGISTRY, TASK_LOG, TEST_EVIDENCE, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, CAPABILITY_REGISTRY | Completed as local engineering validation. Vacancy/substitution candidates now expand over an explicit bounded, duplicate-free charge-state tuple and retain charge metadata in candidate identity. Charge-state labels remain candidate inputs and require Fermi/VBM, correction, finite-size, and real-energy evidence before formation-energy qualification. Readiness: `docs/execution/readiness/TASK-0226.md`. |
| TASK-0227 | Route MACE and MatGL/M3GNet through the relocated MLIP runtime | codex | completed | L2_capability_slice | Extend the project-owned MLIP MCP model registry, runtime profile, aliases, and batch dispatch to `/home/gengzi/apps/mlip_runtime` while keeping unverified packages/checkpoints fail-closed | authorized cluster package/checkpoint installation and CPU smoke only; no scheduler, training, scientific promotion, or claim release | TASK_REGISTRY, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, INTERFACE_REGISTRY, TEST_EVIDENCE | MACE `mace-torch 0.3.16` and MatGL `1.0.0`/DGL `2.4.0` installed under independent environments. MACE-MPA-0 and M3GNet-MP-2021.2.8-PES checkpoints loaded and scored on a 2-atom CPU smoke. MatGL requires `LD_LIBRARY_PATH=/opt/pub/toolkits/anaconda3/lib`; outputs remain MLIP prescreen evidence only. |
| TASK-0228 | ASE genetic structure search with resumable candidate provenance | codex | completed | L2_capability_slice | Add a bounded `ase-ga` crossover/mutation search with deterministic seed, candidate parent/generation records, model-weight provenance, tamper-evident checkpoints, and injected Core `ArtifactStore` persistence | local `ase-ga` and in-memory fixtures only; no VASP, scheduler, remote, claim, or promotion | TASK_REGISTRY, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, TEST_EVIDENCE | Completed source-backed GA candidate search. `ase-ga 1.0.3` is used through project-owned DTOs; full decision context and model weight hash are retained. Session serialization detects tampering and persistence uses the existing Core store port. Ceiling remains `engineering_validation`; no scientific stability or production claim. |
| TASK-0229 | Connect calculator preoptimization to VASP reevaluation admission | codex | in_progress | L2_capability_slice | Batch-preoptimize GA/local candidates through an injected ASE or remote MLIP adapter, preserve model provenance, and bind selected candidates to VASP rendering/preflight/submission-service gates | remote MLIP preoptimization completed under separate TASK-0229 authorization; VASP source bridge and local input binding are implemented; real VASP preflight is blocked before transport by missing/invalid signed submission runtime configuration | TASK_REGISTRY, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY, TEST_EVIDENCE | MACE and MatGL completed real CPU prescreen relaxes; CHGNet, SevenNet, and MatterSim loaded successfully by remote probe. Commits `70c4a7d`, `52a0926`, `25778b3`, and `6b5c530` bind cluster MLIP output summaries and transferred `extxyz` structures to project-confined engineering `PreoptimizationRecord` objects, with assist import and strict controlled-mode authority. `TEST-0854` covers the bridge and focused router regressions. Fresh VASP preflight returns `structure_review_runtime_config_invalid` with no SSH/SLURM attempt. All MLIP outputs remain engineering prescreen evidence; fresh VASP authority/input/submission/parse/qualification is still required. |
# TASK-0329 澄清答案安全摄取与自治科研计划重新规划

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0329 | 接收已持久化自治科研计划的结构化澄清答案，严格绑定原始 `plan_id`/`request_id`，校验答案形状，保留父子 lineage，生成不可覆盖的新计划；材料来源答案只进入 `materials`，其他答案不直接选择科学方法/模型/参数/授权；新增独立 MCP 重新规划入口，仍零项目工具调用、无 `resume_token`、无执行和科学资格提升 | codex | completed | L2_capability_slice | readiness/TASK-0329.md; TEST-0930 / INIT-0437; source-backed RED/GREEN planner/MCP/ResearchPlanStore tests, focused campaign/core tests, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, authorization consumption, scientific-default or claim-release change |
## TASK-0336 Campaign ready task 原子认领与重复 dispatch 防护

| task_id | scope | owner | status | level | reading / acceptance |
|---|---|---|---|---|---|
| TASK-0336 | 为 campaign queue 增加版本化 ready-task dispatch claim；runner 调用前原子认领，冲突 fail-closed，成功绑定真实 `run_id`，失败释放 claim，重启保留未决 claim 并进入 `needs_attention` | codex | completed | L2_capability_slice | readiness/external TASK-0336_READINESS.md; TEST-0937 / INIT-0443; SQLite 多实例竞争、claim/release/dispatch、campaign conflict、restart unresolved claim；PostgreSQL SQL/protocol source check；Ruff/format/compile、repository contracts、diff check；无计算、远端写入、调度动作、MCP 安装/同步 |

## TASK-0337 真实工作台投影统一结果状态与资格边界

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0337 | 为现有 `ResearchWorkbenchProjection` 接入统一、只读的 `result_state` 语义，贯穿 project operation、campaign queue observation、authority rebuild 和离线报告/前端；区分运行中观察、已观察、需复核、未收敛、失败、取消、仅工程验证和内部审查，保持旧 projection 兼容且不自动升级 claim/release | codex | completed | L2_capability_slice | readiness/TASK-0337.md; TEST-0938 / INIT-0444; source-backed RED/GREEN VASP/Gaussian/MD/queue/rebuild/report checks; touched Ruff/format/compile, frontend tests, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, scientific qualification, claim-release or production promotion |

## TASK-0338 澄清答案驱动的自治科研计划重新生成

| Task ID | Scope | Owner | Status | Level | Reading / acceptance |
|---|---|---|---|---|---|
| TASK-0338 | 修复已持久化自治科研计划的澄清答案重新规划，使父计划原始科研问题和路线身份保持不变；材料来源答案继续只进入 `materials`；旧计划缺字段时保守兼容恢复；不执行工具、不消费授权、不提升科学资格 | codex | completed | L2_capability_slice | readiness/TASK-0338.md; TEST-0939 / INIT-0445; source-backed RED/GREEN campaign/MCP/ResearchPlanStore replan tests, focused campaign/core regressions, Ruff/format/compile, repository contracts and diff check; no compute, remote write, scheduler action, MCP installation/sync, authorization consumption, scientific-default or claim-release change |
