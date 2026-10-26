# TASK-0311 执行设计

让Codex从“分析已有轨迹MSD”直接组织一次分析、收回、科研曲线和解释，用户不用写内部步骤。明确方法与资源由Codex根据科研目标和实际数据选择，不用固定数量冒充科学资格。

1. 复用官方GROMACS2022.2 gmx msd，新方法gromacs.msd.atom-3d.v1：静态原子组、三维原子位移、-pbc/-rmpbc、-selrpos atom/-seltype atom。支持XTC/TRR与TPR；禁用未证实的DCD。不新增解析器/绘图库/运行器；现有MDAnalysis仅作开发验收坐标读取。
2. 显式参数 analysis_start_ps/end_ps、msd_restart_ps/max_lag_ps、msd_fit_start_ps/end_ps。拟合是相对起点的滞后时间，不是模拟绝对时间；有限数、正时长、0<=fit_start<fit_end<=max_lag<=分析时长，restart>0且不超过分析时长。静态组名/ID沿用现有安全表达式，不接受注入或动态选择。
3. 原直接MSD缺这些条件会在副作用前明确缺项；科研默认MSD路线接通，RDF/energy保持；显式新模拟+后处理不被当已有结果吞掉，复合问题仍保留不半执行。所有分析字段经项目schema/facade/engine透传，方法/参数、输入/输出hash进入现有分析身份/缓存。
4. 固定XVG曲线显示时间滞后(ps)与MSD(nm²)，方法说明包含组、分析/拟合区间、重启间隔、最大滞后和PBC假设。不把GROMACS两半拟合差叫置信区间或将短轨迹拟合值当可信扩散系数；未实现自动选线性区/独立重复资格。
5. RED -> profile/planner/engine/facade/notes -> 独立源码整包/静态/契约 -> 实际既有轨迹MSD一次和独立坐标oracle、浏览器/报告/重启防重 -> 登记 -> 外存删除设计 -> 精确提交。真实输入位于先前隔离目录，禁止覆盖和新模拟；本机不安装注册项目MCP。

官方来源: https://manual.gromacs.org/documentation/2022.2/onlinehelp/gmx-msd.html ; LGPL2.1外部程序调用，无代码复制。MDAnalysis/MDTraj等可用于额外分析，但不替换已有来源/执行/科研图链；本任务不引入生产依赖。


2026-10-27 真实后端修订: 已保留一次科研入口失败与一次直接引擎诊断。集群唯一GROMACS2022.2在0.01ps帧间隔上抛vector::_M_default_append；官方2022.2源码对时间std::round、拟合起点int转换，以及官方开发者说明证实旧版MSD数值问题。此方法改为要求稳定GROMACS>=2025，分析前核对实际版本，失败/未核验版本不能绑定成功身份；项目入口保留返回码/错误以供Codex诊断。禁止改写物理时间、稀疏取帧或自行换算法来伪造通过。当前可完成旧版拒绝与源码曲线/方法/报告回归，但真实支持版本的数值/浏览器成功验收尚未完成，不能将原设计全部关闭或删除；总体目标继续开放。无依赖缺失，不安装/替换集群共享GROMACS。

新增官方来源: https://raw.githubusercontent.com/gromacs/gromacs/v2022.2/src/gromacs/trajectoryanalysis/modules/msd.cpp ; https://gitlab.com/gromacs/gromacs/-/issues/5051 ; https://gromacs.bioexcel.eu/t/gmx-msd-standard-library-logic-error/11066/2 。仅读取/比较上游源码，无代码复制。

开发验收补充: 用户已允许安装必要开发依赖；在仓库外隔离conda前缀安装nompi GROMACS2025.4，仅作开发数值验收，不安装注册项目MCP，不全局激活、不改变Codex设置或集群共享软件。直接使用生成的实际msd命令与原始XTC/TPR，核对MDAnalysis读取坐标后独立NumPy均方位移；明确这是本机开发数值验收，不能冒充远端2025端到端通过。旧版真实拒绝、支持版本本机数值、来源/固定曲线/报告与浏览器分开记录；远端支持版本完整流程仍开放。


阶段完成记录（2026-10-27）：最终独立源码1094通过/2服务跳过/15集成未选，静态/契约通过；真实远端2022.2运行前拒绝已复验。隔离本机2025.4同原始轨迹实际MSD的7点按实际浮点时间maxlag选择后与独立坐标均方位移最大差4.22e-11 nm²；末lag0.06ps边界仅2个帧对起点，未人为改时间/抽稀。固定科研图/方法/来源/报告及浏览器截图已完成，软件拟合D不显示为已接受的曲线组名。原失败记录保留。完整远端2025+科研入口执行/收回与新进程防重仍开放，因此本任务in_progress、设计保留；已验证源码检查点可提交，不能误称执行设计全部完成或删掉未完工作。
