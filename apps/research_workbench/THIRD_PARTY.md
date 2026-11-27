# 本地项目工作台组件与构建

工作台保留 JupyterLab standalone filebrowser 的完整 `FileBrowser`、
`DocumentManager`、`FileEditor`、`DockPanel`、目录与文档命令，以及 WEAS 的原生
GUI、选择/移动/新增/删除、操作搜索、Undo/Redo、测量和视图控制。容器样式只处理
布局、缩放、焦点和 CSS 冲突；没有重写这两个组件的界面。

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
