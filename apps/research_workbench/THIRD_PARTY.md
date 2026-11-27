# 本地项目工作台组件与构建

工作台保留 JupyterLab standalone filebrowser 的完整 `FileBrowser`、
`DocumentManager`、`FileEditor`、`DockPanel`、目录与文档命令，以及 WEAS 的原生
GUI、选择/移动、操作搜索、Undo/Redo、测量和视图控制。中文常用工具栏和折叠检查器
委托这些原生操作，原生 GUI 完整保留在高级区。原子数量/元素变化通过后端候选预览
保留站点映射，再作为原生 Undo 步骤采用；没有另建编辑器或科学格式 writer。

JupyterLab 的实际组件来自 npm 精确版本（`package-lock.json` 进一步固定所有
传递依赖）。装配参考 JupyterLab `v4.5.0`，commit
`791aecc59e9266990060de7b8616bccbae16912f` 的 `examples/filebrowser`。
该发行系列的 `@jupyterlab/apputils` 版本是 `4.6.0`、services 是 `7.5.0`，
不是把这些模块误写成 `4.5.0`。JupyterLab 使用 Modified BSD / BSD-3-Clause。
FAST `fast-element 1.12.0` / `fast-foundation 2.49.4` 按该 checkout 的
`yarn.lock` 固定；较新的基础库会在主题 design-token 观察中出现递归错误。
共享模型绑定使用公开 `EditorExtensionRegistry` / `ybinding`，与上游 Lab 的
`codemirror-extension` binding 插件一致；仅实例化示例 Factory 会缺失实际文本同步。

WEAS npm `0.2.10`，本地源码参考 commit
`79893dbd97536f3a97dbef7a357c8e6c55352d44`，MIT；Three.js `0.169.0`，MIT；
dat.gui `0.7.9`，Apache-2.0。WEAS 原生文件 import/export 按钮与对应操作搜索
入口禁用，因为其轻量 parser/writer 不是科学格式的权威读写层。工作台的“打开结构”、
“保存结构”和“另存为”通过 canonical geometry API，使用服务端 ASE/pymatgen/
引擎 parser，并执行版本条件写入和回读验证。WEAS 从未序列化项目 POSCAR 或
Gaussian 输入。保存保留浏览器操作栈，切换来源会重新建立栈；相机/颜色/周期显示
不加入保存几何。

WEAS 0.2.10 的 `onOperationAdjusted` 会在 dat.gui 输入自身的 change/blur
处理期间同步重建该控件，引起二次 `removeChild`。adapter 保留原操作/redo 语义，
把原生 Adjust GUI 刷新推迟到焦点离开输入控件之后；native 几何操作没有被改写。

本轮显示适配固定为 `molecule.v1`、`crystal.v1`、`coordination.v1`：白色默认背景、
元素配色、球棍、无全原子编号，晶体预设缩小显示球尺度，配位多面体仍使用 WEAS
原生邻接与 polyhedra 插件。中心元素、邻居和距离只改变显示邻接；科学输入不变。
显示键半径使用原生 `bondManager.bondRadius = 0.05`（原发行默认 `0.1`），保留球棍
层次且不改邻接截断；纯视图配置白名单也保留该显示值。
初次读取和“居中”按可见原生 mesh 的包围盒取景，避免 WEAS 固定 10 Å 留白把小分子
缩得过小；预设、颜色和图层改变会恢复相机。直接晶向使用晶格向量，Miller 法向使用
倒易晶格，非正交晶胞不混用两者。

周期副本选择通过 WEAS `imageAtomsList` 回指 `site_id + lattice offset`，同一真实
站点的不同副本可测跨胞距离，保存只发送真实站点。固定方向按 Cartesian `x/y/z`
或 fractional `a/b/c` 明确显示。科学属性由 adapter 独立保留，候选采用/撤销/保存
均保留 `site_properties` 和约束，并在保存更换 source hash 后映射历史约束的 ID。
候选采用后仍能原生移动、旋转、编辑坐标或晶胞；显式另存发送 `final_edit`，后端重放
候选链并记录最终的坐标/晶胞编辑。带计算标签或 CIF 来源可先生成候选再另存；无序
或部分占据 CIF 仅显示来源与占据信息，不把占位点画成有序真实原子。

PNG 适配使用原生 WebGL renderer 和 CSS2D 标签投影，支持精确像素尺寸、透明背景、
cell/axes/labels/measurement/legend 图层，并在 `finally` 恢复背景、相机与交互分辨率。
纯视图配置只白名单保存相机（含正交视窗）、预设、背景、元素颜色/显示半径、显示
尺度、图层、周期范围、viewport/DPR 和最后的 PNG 选项；不调用完整 WEAS state
import/export，也不恢复原子。未在白名单中的原生高级设置不声称能完整恢复。

场数据仅在显式加载时通过生产 API 读取派生网格，保留源 hash/字节数、单位、原/显示
dimensions、origin、非正交 cell/step vectors 和降采样索引。低/标准/高质量和可选
各轴分辨率限制控制显示网格，WEAS 原生正负 isosurface 插件使用原始数组顺序和实际
坐标映射。原生采样边界 cap 在其图例中单独标记。旋转/缩放不重新请求网格；结构
坐标、晶胞、PBC 或元素不再匹配时移除旧场显示，保留浏览器草稿。

释放三维视图时移除构造期间的 window/document/host 监听器和 adapter 监听器，
断开 ResizeObserver、停止动画并释放 renderer/context、geometry、material、texture
和 DOM 标签。适配还处理上游 dat.gui 移动后 `destroy` 的父节点假设，以及 cell
重绘移除坐标组时遗漏的 GPU 资源；不修改 node_modules 或上游发行包。

结果区完整使用现有 `app.js`、`task_scope.js` 和样式，通过一个 iframe 避免全局
DOM ID 和 CSS 冲突。Plotly `2.35.2`（MIT）和现有 3Dmol 均随安装本地提供，
运行时没有 CDN。完整依赖版权、LICENSE/NOTICE 文件汇总在
`workbench-assets/THIRD_PARTY_LICENSES.txt`，不因压缩 bundle 而移除。

## 可重复构建

在本目录运行 `npm ci --no-audit --no-fund`，随后 `npm run build`。
Node/npm 只在开发构建时需要，用户启动本地服务不运行 npm。
构建入口遵循上游 TypeScript + webpack 组合。`package-lock.json` 固定版本、
registry tarball URL 与 integrity；`workbench-assets/asset-manifest.json` 记录全部
离线运行文件、SHA-256、上游版本和 lockfile SHA-256，由安装器精确复制和校验。
不向安装包加入 `node_modules`、开发 source、编译临时目录或验收项目。

结构浏览器验证使用外置 `CHEM_COMPUTE_FRONTEND_EVIDENCE`：先 `npm run build`、
`npm run build:structure-harness`，再运行 `npm run test:structure:visual`。测试 bundle
仅写 evidence 的 `harness/`，不进入运行清单。固定分子/非正交晶体/表面 fixture 在
`tests/structure-fixtures.cjs`，验证透明像素、标签合成、精确尺寸、相机与 dirty/Undo、
纯视图配置、周期副本实际点击/跨胞测量，以及 100/1000/10000/100000 原子的实测性能
和六轮释放。100000 是容量实测，不作为高质量编辑或 30 FPS 的通过承诺。

`npm run test:structure:live` 额外要求 `CHEM_COMPUTE_WORKBENCH_URL` 和已登记的隔离
`CHEM_COMPUTE_WORKBENCH_PROJECT`，项目包含 `POSCAR`（非正交、SD）、`labelled.extxyz`、
`residues.gro`、`ordered.cif`、`slab.vasp`、`water.gjf`、`field-associated.extxyz` 及
`nonorthogonal_origin.cube` 验证 fixture。脚本只创建唯一 `browser-*` 文件，真实验证
普通 HTTP 的候选/转换/损失确认/另存/回读、属性与约束映射、吸附文件来源、无序占据
说明和场数据关联；原 fixture hash 保持不变。该测试不执行远端作业。

## 服务接缝

`ProjectDrive` 实现 Jupyter Contents 的真实文件、上传、下载、复制、移动、重命名、
删除、新建和 checkpoints；每个登记项目绑定独立 drive。每个文档 context 固定其
初次加载（或用户显式重新读取）的 SHA-256。Jupyter 保存前后的 metadata GET 不会
更新该 base，PUT 仍由服务器在共享锁中核对。冲突时保留浏览器 dirty buffer，并可
并排查看磁盘内容与草稿、另存或显式重新读取。

服务能力通过接口注入；不构造会后台轮询的 Jupyter `ServiceManager`。Kernel、
session、kernelspec、terminal、nbconvert、Jupyter websocket 与语言包网络请求都
禁用，未知能力本地报错。`DocumentManager.autosave = false`；只有显式保存写磁盘。
翻译使用本地 `nullTranslator`。SSE 刷新目录和任务 snapshot，绝不调用文档 reload
或覆盖未保存的结构/参数草稿。跨项目切换保留各自已打开的文档与未保存内容。

常驻首页通过普通 `GET /api/projects`、`GET /api/tasks` 读取动态项目目录与跨项目
任务快照，监听 `projects.updated` 并每 4 秒补读；读目录清单不重建已经打开的
FileBrowser/FileEditor/WEAS 工作区，也不改变活动项目、已选任务或草稿。项目选择
显示完整父路径，task 按 project/root/task identity 区分；空目录清单显示正常添加
入口，`POST /api/projects {path}` 添加本机已有目录，无需重启。不可用目录及旧历史
集中在可展开区域，读取错误不能变成“空成功”。总览状态与时长/资源来自已记录 API
字段，明确显示调度器采样时间，缺失值为 `Not provided`，总览刷新不发集群查询。

`tests/hub-live.cjs` 验证实际产品页面和独立普通程序 actor：空服务正常首页、启动后
发现 Agent 项目、同任务 ID 跨根目录区分、活动项目/同一 dirty editor 不被动态列表
替换、切换项目保持草稿、点击跨项目任务定位、网页添加目录和目录不可用说明。只在
`CHEM_COMPUTE_HUB_EVIDENCE` 下创建唯一 fixture，使用给定 `CHEM_COMPUTE_HUB_ACTOR`
执行最小本地准备，不提交远端计算。已有组件集成脚本还验证总览分类和真实 API 字段
显示，同时保留文件竞争保存与结构 Undo/Redo 回归。
