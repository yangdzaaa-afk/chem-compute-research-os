/* The assembly retains JupyterLab v4.5.0 examples/filebrowser's complete
 * FileBrowser/DocumentManager/FileEditor/DockPanel and native commands.
 * Copyright (c) Jupyter Development Team. Modified BSD; see THIRD_PARTY.md.
 */
import { CodeMirrorEditorFactory, CodeMirrorMimeTypeService, EditorExtensionRegistry, EditorLanguageRegistry, ybinding } from "@jupyterlab/codemirror";
import type { IYText } from "@jupyter/ydoc";
import { DocumentManager } from "@jupyterlab/docmanager";
import { DocumentRegistry } from "@jupyterlab/docregistry";
import { PathExt } from "@jupyterlab/coreutils";
import { FileBrowser, FileDialog, Uploader, FilterFileBrowserModel } from "@jupyterlab/filebrowser";
import type { Contents } from "@jupyterlab/services";
import { FileEditorFactory } from "@jupyterlab/fileeditor";
import { Dialog, InputDialog, showDialog } from "@jupyterlab/apputils";
import { nullTranslator } from "@jupyterlab/translation";
import { ToolbarButton } from "@jupyterlab/ui-components";
import { CommandRegistry } from "@lumino/commands";
import { Signal } from "@lumino/signaling";
import { BoxPanel, DockPanel, Menu, SplitPanel, StackedPanel, Widget } from "@lumino/widgets";
import { ProjectDrive, createServices } from "./contents";
import { WorkbenchApi, errorText } from "./api";

class ProjectFileBrowserModel extends FilterFileBrowserModel {
  readonly directoryLoaded = new Signal<this, void>(this);
  protectionWarnings: Array<{ code?: string; task_id?: string; event_id?: string }> = [];

  protected handleContents(contents: Contents.IModel): void {
    super.handleContents(contents);
    const warnings = (contents as Contents.IModel & { protection_warnings?: ProjectFileBrowserModel["protectionWarnings"] }).protection_warnings;
    this.protectionWarnings = Array.isArray(warnings) ? warnings : [];
    this.directoryLoaded.emit();
  }
}

/** Keep directory request state next to the upstream listing it describes. */
class ProjectFileBrowser extends FileBrowser {
  readonly directoryStatus = new Widget();
  readonly addressEditor = new Widget();
  get breadcrumbs(): Widget { return this.crumbs; }

  constructor(options: FileBrowser.IOptions) {
    super(options);
    this.directoryStatus.addClass("wb-directory-status");
    this.directoryStatus.node.setAttribute("role", "status");
    this.directoryStatus.node.setAttribute("aria-live", "polite");
    this.mainPanel.insertWidget(2, this.directoryStatus);
    this.addressEditor.addClass("wb-directory-address");
    this.addressEditor.hide();
    this.mainPanel.insertWidget(1, this.addressEditor);
  }
}

export class FilePane {
  readonly drive: ProjectDrive;
  readonly docs: DocumentManager;
  readonly browser: FileBrowser;
  readonly panel: SplitPanel;
  readonly dock = new DockPanel();
  readonly browserVisibilityChanged = new Signal<this, boolean>(this);
  private readonly right = new BoxPanel({ direction: "top-to-bottom", spacing: 0 });
  private readonly detail = new StackedPanel();
  private contentHeader: Widget | null = null;
  private readonly contentResizeObserver: ResizeObserver;
  private contentResizeFrame: number | null = null;
  private contentWidth = 0;
  private expandedSizes = [0.3, 0.7];
  private dragStartSizes: number[] | null = null;
  private breadcrumbTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly watchedTabBars = new WeakSet<object>();
  private readonly scientificViews = new Map<string, Widget>();
  private readonly empty = document.createElement("div");
  readonly commands = new CommandRegistry();
  private active: Widget | null = null;
  private selectedPath = "";
  private readonly widgets = new Set<Widget>();
  private readonly menu: Menu;
  private readonly services;
  private readonly keydown: (event: KeyboardEvent) => void;

  constructor(
    readonly host: HTMLElement,
    api: WorkbenchApi,
    readonly notify: (text: string, error?: boolean) => void,
    readonly selected: (path: string) => void,
    readonly openSpecial: (kind: "structure" | "parameters", path: string) => void,
    readonly previewFile?: (path: string) => void
  ) {
    this.drive = new ProjectDrive(api);
    this.services = createServices(this.drive);
    const registry = new DocumentRegistry();
    this.docs = new DocumentManager({
      registry,
      manager: this.services,
      opener: {
        opened: { connect: () => false, disconnect: () => false },
        open: widget => {
          if (!this.widgets.has(widget)) {
            widget.title.closable = true;
            this.dock.addWidget(widget, { mode: "tab-after" });
            this.widgets.add(widget);
            this.empty.hidden = true;
            const context = this.docs.contextForWidget(widget);
            if (context) {
              this.drive.bind(context, context.localPath);
              const syncReadOnly = () => {
                const readOnly = context.contentsModel?.writable === false;
                context.model.readOnly = readOnly;
                const editor = (widget as unknown as { content: { editor: { setOption(name: string, value: boolean): void } } }).content.editor;
                editor.setOption("readOnly", readOnly);
              };
              void context.ready.then(syncReadOnly);
              context.fileChanged.connect(syncReadOnly);
            }
            widget.disposed.connect(() => {
              this.widgets.delete(widget);
              this.empty.hidden = this.widgets.size > 0;
              if (this.active === widget) { this.active = null; this.selectedPath = ""; this.selected(""); }
              queueMicrotask(() => this.syncActiveTab());
            });
          }
          this.dock.activateWidget(widget);
          this.active = widget;
          this.selectedPath = this.context?.localPath || "";
          this.publishActive();
        }
      }
    });
    this.docs.autosave = false;
    const languages = new EditorLanguageRegistry();
    EditorLanguageRegistry.getDefaultLanguages().forEach(language => languages.addLanguage(language));
    const extensions = new EditorExtensionRegistry();
    EditorExtensionRegistry.getDefaultExtensions().forEach(extension => extensions.addExtension(extension));
    // The standalone example omits the Lab plugin which installs the Yjs
    // editor/model binding. Reuse that same published binding here; otherwise
    // text can appear edited while the document model still contains old bytes.
    extensions.addExtension({
      name: "shared-model-binding",
      factory: ({ model }) => {
        const shared = model.sharedModel as IYText;
        return EditorExtensionRegistry.createImmutableExtension(ybinding({
          ytext: shared.ysource, undoManager: shared.undoManager ?? undefined
        }));
      }
    });
    const factoryService = new CodeMirrorEditorFactory({ languages, extensions });
    registry.addWidgetFactory(new FileEditorFactory({
      editorServices: { factoryService, mimeTypeService: new CodeMirrorMimeTypeService(languages) },
      factoryOptions: {
        name: "Editor", modelName: "text", fileTypes: ["*"], defaultFor: ["*"],
        preferKernel: false, canStartKernel: false
      }
    }));
    const model = new ProjectFileBrowserModel({ manager: this.docs });
    const browser = new ProjectFileBrowser({
      id: `files-${api.project.id}`, model, translator: nullTranslator,
      handleOpenFile: path => this.previewFile ? this.previewFile(path) : void this.docs.openOrReveal(path)
    });
    this.browser = browser;
    this.browser.addClass("wb-filebrowser");
    this.browser.showFullPath = true;
    this.installDirectoryAddress(browser, model);
    const directoryMessage = document.createElement("span");
    const retryDirectory = document.createElement("button");
    retryDirectory.textContent = "重新读取目录";
    retryDirectory.addEventListener("click", () => void this.perform(() => model.cd(".")));
    browser.directoryStatus.node.append(directoryMessage, retryDirectory);
    const directoryState = (state: "loading" | "error" | "empty" | "ready" | "warning", message: string) => {
      browser.directoryStatus.node.dataset.state = state;
      directoryMessage.textContent = message;
      browser.directoryStatus.setHidden(state === "ready");
      retryDirectory.hidden = state !== "error";
      browser.node.setAttribute("aria-busy", String(state === "loading"));
    };
    // Upstream cd emits connectionFailure and resolves after a failed request;
    // catching the returned promise alone would leave an apparently empty tree.
    const originalCd = model.cd.bind(model);
    model.cd = async (path = ".") => {
      if (path !== "." || model.items().next().done || browser.directoryStatus.node.dataset.state !== "ready") directoryState("loading", "正在读取项目文件…");
      await originalCd(path);
    };
    model.directoryLoaded.connect(() => {
      const empty = model.items().next().done;
      const warnings = model.protectionWarnings;
      if (warnings.length) {
        const targets = warnings.slice(0, 3).map(item => `${item.task_id || "任务"}/${item.event_id || "事件"}`);
        directoryState("warning", `目录已打开。${warnings.length} 条旧任务记录待迁移：${targets.join("、")}${warnings.length > targets.length ? " 等" : ""}。为保护历史输入，当前项目文件暂设为只读。`);
      } else {
        directoryState(empty ? "empty" : "ready", empty ? "此目录暂无文件。可新建文件、文件夹或上传。" : "");
      }
    });
    model.connectionFailure.connect((_sender, error) => {
      directoryState("error", `文件目录读取失败：${errorText(error)}`);
    });
    this.browser.toolbar.addItem("new-file", new ToolbarButton({ label: "新文件", onClick: () => void this.perform(async () => {
      const created = await this.docs.newUntitled({ type: "file", path: model.path });
      if (this.previewFile) this.previewFile(created.path);
      else this.docs.open(created.path);
    }) }));
    this.browser.toolbar.addItem("new-directory", new ToolbarButton({ label: "文件夹", onClick: () => void this.perform(async () => {
      await this.docs.newUntitled({ type: "directory", path: model.path });
    }) }));
    this.browser.toolbar.addItem("upload", new Uploader({ model, label: "上传" }));
    this.browser.toolbar.addItem("refresh", new ToolbarButton({ label: "刷新", onClick: () => void this.perform(() => model.refresh()) }));
    this.panel = new SplitPanel();
    this.panel.addClass("wb-file-panel");
    this.panel.addClass("jp-ThemedContainer");
    this.panel.addWidget(this.browser);
    this.right.addClass("wb-file-content");
    this.detail.addClass("wb-file-detail");
    this.detail.addWidget(this.dock);
    this.right.addWidget(this.detail);
    BoxPanel.setStretch(this.detail, 1);
    this.panel.addWidget(this.right);
    SplitPanel.setStretch(this.browser, 0);
    SplitPanel.setStretch(this.right, 1);
    this.panel.setRelativeSizes([0.3, 0.7]);
    this.dock.spacing = 5;
    this.dock.layoutModified.connect(() => this.syncActiveTab());
    this.panel.node.addEventListener("pointerdown", event => {
      if ((event.target as Element).closest(".lm-SplitPanel-handle")) this.dragStartSizes = this.panel.relativeSizes();
    }, true);
    this.panel.handleMoved.connect(() => {
      requestAnimationFrame(() => {
        if (!this.browser.isHidden && this.browser.node.getBoundingClientRect().width < 120) {
          if (this.dragStartSizes) this.expandedSizes = this.dragStartSizes;
          this.toggleBrowser(true);
        } else if (!this.browser.isHidden) this.expandedSizes = this.panel.relativeSizes();
        this.dragStartSizes = null; this.resize();
      });
    });
    this.empty.className = "wb-file-empty";
    const emptyTitle = document.createElement("h2"); emptyTitle.textContent = "从左侧选择文件开始";
    const emptyHelp = document.createElement("p"); emptyHelp.textContent = "点击结构文件查看三维模型，点击参数文件编辑参数，其他文件直接显示原文。双击文件夹进入目录。";
    this.empty.append(emptyTitle, emptyHelp); this.dock.node.append(this.empty);
    const filesOnly = () => {
      const selected = [...this.browser.selectedItems()];
      return selected.length > 0 && selected.every(item => item.type !== "directory");
    };
    const actions: Record<string, { label: string; execute: () => unknown; isEnabled?: () => boolean; caption?: string }> = {
      "file-open": { label: "打开", execute: async () => {
        const items = [...this.browser.selectedItems()];
        const directory = items.find(item => item.type === "directory");
        if (directory) {
          await model.cd("/" + this.services.contents.localPath(directory.path));
        } else {
          for (const item of items) this.previewFile ? this.previewFile(item.path) : this.docs.openOrReveal(item.path);
        }
      } },
      "file-rename": { label: "重命名", execute: () => this.browser.rename() },
      "file-cut": { label: "剪切", execute: () => this.browser.cut() },
      "file-copy": { label: "复制", isEnabled: filesOnly, caption: "仅复制文件；目录可剪切移动或重命名。", execute: () => this.browser.copy() },
      "file-paste": { label: "粘贴", execute: () => this.browser.paste() },
      "file-duplicate": { label: "创建副本", isEnabled: filesOnly, caption: "仅复制文件；目录可剪切移动或重命名。", execute: () => this.browser.duplicate() },
      "file-delete": { label: "删除", execute: () => this.browser.delete() },
      "file-download": { label: "下载", execute: () => this.browser.download() },
      "file-save": { label: "保存", isEnabled: () => !!this.context?.canSave, execute: () => this.save() },
      "file-save-as": { label: "另存为", isEnabled: () => !!this.context, execute: () => this.saveAs() },
      "file-structure": { label: "打开结构", execute: () => this.openSelection("structure") },
      "file-parameters": { label: "打开参数", execute: () => this.openSelection("parameters") }
    };
    for (const [id, action] of Object.entries(actions)) this.commands.addCommand(id, { ...action, execute: () => this.perform(action.execute) });
    this.commands.addKeyBinding({ keys: ["Enter"], selector: ".jp-DirListing", command: "file-open" });
    this.commands.addKeyBinding({ keys: ["Accel S"], selector: ".jp-CodeMirrorEditor", command: "file-save" });
    this.keydown = event => this.commands.processKeydownEvent(event);
    host.addEventListener("keydown", this.keydown);
    host.addEventListener("focusin", event => {
      for (const widget of this.widgets) if (widget.node.contains(event.target as Node)) {
        this.active = widget; this.selectedPath = this.context?.localPath || ""; this.publishActive(); break;
      }
    });
    this.menu = new Menu({ commands: this.commands });
    this.menu.addClass("jp-ThemedContainer");
    for (const id of ["file-open", "file-structure", "file-parameters", "file-rename", "file-cut", "file-copy", "file-paste", "file-duplicate", "file-download", "file-delete"]) this.menu.addItem({ command: id });
    this.browser.node.addEventListener("contextmenu", event => {
      event.preventDefault(); this.menu.open(event.clientX, event.clientY);
    });
    this.browser.selectionChanged.connect(() => {
      const items = [...this.browser.selectedItems()];
      const item = items[0];
      this.selectedPath = item?.type === "directory" ? "" : item?.path || this.context?.localPath || "";
      this.selected(this.selectedPath);
    });
    this.browser.node.addEventListener("click", event => {
      if (!(event.target as Element).closest(".jp-DirListing-item")) return;
      const items = [...this.browser.selectedItems()];
      if (items.length === 1 && items[0].type !== "directory") this.previewFile?.(items[0].path);
    });
    this.drive.documentChanged.connect((_sender, path) => {
      if (path === this.context?.localPath) this.publishActive();
    });
    Widget.attach(this.panel, host);
    this.contentResizeObserver = new ResizeObserver(entries => {
      const width = entries[0]?.contentRect.width || 0;
      if (width <= 0) { this.contentWidth = 0; return; }
      if (Math.abs(width - this.contentWidth) <= 0.5) return;
      this.contentWidth = width;
      if (this.contentResizeFrame !== null) cancelAnimationFrame(this.contentResizeFrame);
      this.contentResizeFrame = requestAnimationFrame(() => {
        this.contentResizeFrame = null;
        if (!this.panel.isDisposed) this.resize();
      });
    });
    this.contentResizeObserver.observe(this.right.node);
    void model.cd("").catch(error => this.notify(errorText(error), true));
  }

  get context(): DocumentRegistry.Context | undefined {
    return this.active ? this.docs.contextForWidget(this.active) : undefined;
  }

  get dirty(): boolean { return [...this.widgets].some(widget => this.docs.contextForWidget(widget)?.model.dirty); }

  get currentPath(): string {
    return this.selectedPath;
  }

  get browserCollapsed(): boolean { return this.browser.isHidden; }

  toggleBrowser(collapsed = !this.browserCollapsed): void {
    if (collapsed === this.browserCollapsed) return;
    if (collapsed && this.browser.node.getBoundingClientRect().width >= 120) this.expandedSizes = this.panel.relativeSizes();
    this.browser.setHidden(collapsed);
    if (!collapsed) this.panel.setRelativeSizes(this.expandedSizes);
    this.browserVisibilityChanged.emit(collapsed);
    this.resize(); requestAnimationFrame(() => this.resize());
  }

  mountContentHeader(node: HTMLElement): void {
    this.contentHeader?.dispose();
    this.contentHeader = new Widget({ node });
    BoxPanel.setStretch(this.contentHeader, 0);
    this.right.insertWidget(0, this.contentHeader);
    node.style.contain = "layout style";
    this.resize();
  }

  private syncActiveTab(): void {
    for (const bar of this.dock.tabBars()) {
      if (!this.watchedTabBars.has(bar)) {
        this.watchedTabBars.add(bar);
        bar.currentChanged.connect(() => this.syncActiveTab());
      }
      requestAnimationFrame(() => {
        [...bar.contentNode.children].forEach((tab, index) => {
          const icon = tab.querySelector<HTMLElement>(".lm-TabBar-tabCloseIcon");
          const title = bar.titles[index];
          if (!icon || !title?.closable) return;
          icon.setAttribute("role", "button"); icon.tabIndex = 0;
          icon.setAttribute("aria-label", `关闭 ${title.label}`); icon.title = `关闭 ${title.label}`;
          icon.onkeydown = event => {
            if (event.key === "Enter" || event.key === " ") { event.preventDefault(); event.stopPropagation(); title.owner.close(); }
          };
        });
      });
    }
    const selected = [...this.dock.selectedWidgets()].filter(widget => this.widgets.has(widget) && !widget.isDisposed);
    if (this.active && selected.includes(this.active)) return;
    this.active = selected[0] || null;
    this.selectedPath = this.context?.localPath || "";
    this.selected(this.selectedPath);
  }

  private installDirectoryAddress(browser: ProjectFileBrowser, model: ProjectFileBrowserModel): void {
    let sequence = 0;
    const crumbs = browser.breadcrumbs;
    const input = document.createElement("input"); input.setAttribute("aria-label", "项目目录地址"); input.spellcheck = false;
    const go = document.createElement("button"); go.textContent = "前往";
    const cancel = document.createElement("button"); cancel.textContent = "取消";
    const error = document.createElement("p"); error.className = "wb-directory-address-error"; error.setAttribute("role", "alert"); error.hidden = true;
    browser.addressEditor.node.append(input, go, cancel, error);
    const stopEditing = () => { sequence++; browser.addressEditor.hide(); crumbs.show(); error.hidden = true; this.resize(); browser.node.focus(); };
    const edit = () => {
      sequence++; this.toggleBrowser(false); input.disabled = false; go.disabled = false;
      if (this.breadcrumbTimer) { clearTimeout(this.breadcrumbTimer); this.breadcrumbTimer = null; }
      const path = this.services.contents.localPath(model.path);
      input.value = this.drive.api.project.root.replace(/\/$/, "") + (path ? "/" + path : "");
      crumbs.hide(); browser.addressEditor.show(); error.hidden = true; this.resize(); input.focus(); input.select();
    };
    const navigate = async () => {
      const request = ++sequence;
      const root = this.drive.api.project.root.replace(/\/$/, "");
      const entered = input.value.trim();
      let relative = (entered === root ? "" : entered.startsWith(root + "/") ? entered.slice(root.length + 1) : entered).replace(/^\/+|\/+$/g, "");
      input.disabled = true; go.disabled = true; error.hidden = true;
      try {
        if (relative.split("/").includes("..")) throw new Error("目录地址不能越出当前项目。");
        relative = PathExt.normalize(relative);
        if (relative === ".") relative = "";
        const target = await this.drive.get(relative, { type: "directory", content: false });
        if (request !== sequence) return;
        if (target.type !== "directory") throw new Error("请选择当前项目内的文件夹地址。");
        await model.cd("/" + relative);
        if (this.services.contents.localPath(model.path) !== relative) throw new Error("目录未能打开；当前目录和草稿已保留。");
        stopEditing();
      } catch (failure) { if (request === sequence) { error.textContent = `无法前往该目录：${errorText(failure)}`; error.hidden = false; } }
      finally { if (request === sequence) { input.disabled = false; go.disabled = false; if (!browser.addressEditor.isHidden) input.focus(); } }
    };
    go.onclick = () => void navigate(); cancel.onclick = stopEditing;
    input.onkeydown = event => {
      if (event.key === "Enter") { event.preventDefault(); void navigate(); }
      else if (event.key === "Escape") { event.preventDefault(); stopEditing(); }
    };
    crumbs.node.title = "单击任意层级跳转；双击编辑目录地址（Alt+D）";
    crumbs.node.addEventListener("click", event => {
      const target = (event.target as Element).closest<HTMLElement>(".jp-BreadCrumbs-item, .jp-BreadCrumbs-home");
      if (!target) return;
      event.preventDefault(); event.stopImmediatePropagation();
      if (this.breadcrumbTimer) clearTimeout(this.breadcrumbTimer);
      const destination = target.classList.contains("jp-BreadCrumbs-home") ? "/" : "/" + target.dataset.path;
      this.breadcrumbTimer = setTimeout(() => { this.breadcrumbTimer = null; void this.perform(() => model.cd(destination)); }, 280);
    }, true);
    crumbs.node.addEventListener("dblclick", event => { event.preventDefault(); event.stopImmediatePropagation(); edit(); }, true);
    this.host.addEventListener("keydown", event => {
      if (event.altKey && event.key.toLowerCase() === "d") { event.preventDefault(); edit(); }
    });
  }

  mountScientificViews(views: { structure: HTMLElement; parameters: HTMLElement }): void {
    for (const [mode, node] of Object.entries(views)) {
      node.hidden = false;
      const widget = new Widget({ node });
      this.scientificViews.set(mode, widget); this.detail.addWidget(widget); widget.hide();
      node.hidden = true;
    }
  }

  showMode(mode: "files" | "structure" | "parameters"): void {
    this.dock.setHidden(mode !== "files");
    for (const [id, widget] of this.scientificViews) {
      widget.node.hidden = id !== mode; widget.setHidden(id !== mode);
    }
    this.resize();
  }

  openText(path: string): void { this.docs.openOrReveal(path); }

  /** Use Jupyter's native project-scoped browser for entries outside the file tab. */
  async chooseProjectFile(kind: "structure" | "parameters" = "structure"): Promise<string | null> {
    const path = this.browser.model.path;
    try {
      // OpenDialog creates its browser asynchronously and only logs initial
      // failures. Check the same directory first so an unavailable project is
      // reported to the user instead of opening an empty dialog.
      await this.drive.get(path, { type: "directory", content: true });
      const result = await FileDialog.getOpenFiles({
        manager: this.docs,
        title: kind === "parameters" ? "选择参数文件" : "选择结构文件",
        label: kind === "parameters"
          ? "浏览当前项目，选择 INCAR、Gaussian、GROMACS 或其他参数文件。目录可双击进入。"
          : "浏览当前项目，选择 POSCAR、CIF、XYZ、GRO 或 Gaussian 结构文件。目录可双击进入。",
        defaultPath: path,
        host: this.host.closest(".wb-shell") as HTMLElement | undefined
      });
      if (!result.button.accept) return null;
      const selected = result.value?.find(item => item.type !== "directory");
      if (!selected) { this.notify(`请选择一个${kind === "parameters" ? "参数" : "结构"}文件；目录可双击进入。`); return null; }
      this.selectedPath = selected.path;
      this.selected(selected.path);
      return selected.path;
    } catch (error) {
      this.notify(`项目文件读取失败，无法选择${kind === "parameters" ? "参数" : "结构"}：${errorText(error)}`, true);
      return null;
    }
  }

  private publishActive(): void {
    const context = this.context;
    if (context && (!this.selectedPath || this.selectedPath === context.localPath)) this.selected(context.localPath);
  }

  private openSelection(kind: "structure" | "parameters"): void {
    const item = this.browser.selectedItems().next().value;
    if (item && item.type !== "directory") this.openSpecial(kind, item.path);
  }

  async perform<T>(action: () => T | Promise<T>): Promise<T | undefined> {
    try { return await action(); }
    catch (error) { this.notify(errorText(error), true); return undefined; }
  }

  async save(): Promise<void> {
    const context = this.context;
    if (!context) return;
    if (!context.canSave) { this.notify("该文件是只读或已封存输入；请另存为新的项目文件或创建下一轮。"); return; }
    await context.save();
    if (!context.model.dirty) {
      const identity = this.drive.documentState(context.localPath);
      if (identity?.external) context.model.dirty = true;
      this.notify(`${identity?.recordingPending ? "文件已保存，版本记录未完成，待检查" : "已保存"} ${context.localPath} · SHA-256 ${identity?.hash || "Not provided"} · 待检查${identity?.external ? " · 外部修改待核对，浏览器草稿已保留" : ""}`);
    }
  }

  async saveAs(): Promise<void> {
    const context = this.context;
    if (!context) return;
    const oldPath = context.localPath;
    let savedPath: string | null = null;
    const saved = (_sender: unknown, change: { type: string; newValue: { path?: string } | null }) => {
      if (change.type === "save" && change.newValue?.path) savedPath = change.newValue.path;
    };
    this.drive.fileChanged.connect(saved);
    try {
      const accepted = await context.saveAs();
      if (accepted && savedPath && savedPath !== oldPath) {
        this.docs.openOrReveal(savedPath);
        this.notify(`已另存 ${savedPath}。原文件与原浏览器草稿保留，已打开新文件版本。`);
      }
    } finally { this.drive.fileChanged.disconnect(saved); }
  }

  async compareDisk(): Promise<void> {
    const context = this.context;
    if (!context) return;
    const disk = await this.drive.get(context.localPath, { content: true, format: "text", hash: true });
    const body = new Widget();
    body.addClass("wb-diff");
    for (const [label, value] of [[`浏览器草稿 · base ${this.drive.documentState(context.localPath)?.hash}`, context.model.toString()], [`磁盘当前版 · ${disk.hash}`, String(disk.content)]]) {
      const field = document.createElement("label"); field.textContent = label;
      const text = document.createElement("textarea"); text.readOnly = true; text.value = value; text.spellcheck = false;
      field.append(text); body.node.append(field);
    }
    await showDialog({ title: context.localPath, body, buttons: [Dialog.okButton({ label: "保留草稿并关闭" })] });
  }

  async reload(): Promise<void> {
    const context = this.context;
    if (!context) return;
    if (context.model.dirty) {
      const result = await showDialog({ title: "重新读取磁盘", body: "当前编辑器有未保存草稿；重新读取会丢弃这份浏览器草稿。可先查看差异或另存为。", buttons: [Dialog.cancelButton(), Dialog.warnButton({ label: "重新读取" })] });
      if (!result.button.accept) return;
    }
    await context.revert();
    this.publishActive();
  }

  async checkpoint(action: "create" | "restore" | "delete"): Promise<void> {
    const context = this.context;
    if (!context) return;
    if (action === "create") {
      const cp = await context.createCheckpoint(); this.notify(`已记录磁盘版本检查点 ${cp.id}`); return;
    }
    const checkpoints = await context.listCheckpoints();
    if (!checkpoints.length) { this.notify("没有可用的检查点。"); return; }
    const chosen = await InputDialog.getItem({ title: action === "restore" ? "恢复磁盘检查点为新版本" : "删除检查点引用", items: checkpoints.map(cp => `${cp.id} · ${cp.last_modified}`), current: 0 });
    if (!chosen.button.accept || !chosen.value) return;
    const id = checkpoints.find(cp => chosen.value?.startsWith(cp.id + " · "))?.id;
    if (!id) return;
    if (action === "delete") await context.deleteCheckpoint(id);
    else { await this.drive.restoreCheckpoint(context.localPath, id); this.notify("检查点已恢复为磁盘新版本。编辑器草稿保持原样；请查看差异或显式重新读取。"); }
  }

  resize(): void {
    const header = this.contentHeader?.node;
    if (header && this.right.node.getBoundingClientRect().width > 0) {
      // Lumino LayoutItem defaults to contain:strict. Size containment would
      // make height:auto measure only padding, excluding wrapped controls.
      header.style.contain = "layout style";
      header.style.minHeight = "0"; header.style.maxHeight = ""; header.style.height = "auto";
      const height = Math.ceil(header.getBoundingClientRect().height);
      header.style.minHeight = `${height}px`; header.style.maxHeight = `${height}px`;
      BoxPanel.setSizeBasis(this.contentHeader!, height);
    }
    this.right.fit(); this.panel.fit(); this.panel.update();
  }

  dispose(): void {
    this.contentResizeObserver.disconnect();
    if (this.contentResizeFrame !== null) cancelAnimationFrame(this.contentResizeFrame);
    if (this.breadcrumbTimer) clearTimeout(this.breadcrumbTimer);
    this.host.removeEventListener("keydown", this.keydown);
    this.menu.dispose(); this.panel.dispose(); this.docs.dispose(); this.services.dispose();
  }
}
