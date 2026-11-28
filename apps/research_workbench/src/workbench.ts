import "@jupyterlab/application/style/index.css";
import "@jupyterlab/codemirror/style/index.css";
import "@jupyterlab/filebrowser/style/index.css";
import "@jupyterlab/theme-light-extension/style/theme.css";
import "weas-style";
import "workbench-style";
import { FilePane } from "./file-pane";
import { StructurePane } from "./structure-pane";
import { ParametersPane } from "./parameters-pane";
import { TasksPane } from "./tasks-pane";
import { Project, ProjectCatalog, ReadIssue, TaskOverview, WorkbenchApi, errorText, requestJson } from "./api";
import { HubPane, projectLabel } from "./hub-pane";

type View = "hub" | "files" | "structure" | "parameters" | "tasks" | "results";
type FileView = "files" | "structure" | "parameters";
const isFileView = (view: View): view is FileView => ["files", "structure", "parameters"].includes(view);
const preferredFileView = (path: string): FileView => {
  const name = path.split("/").pop() || "";
  if (/^(?:POSCAR|CONTCAR)(?:\..*)?$/i.test(name) || /\.(?:vasp|poscar|cif|xyz|extxyz|gro|gjf|com)$/i.test(name)) return "structure";
  if (/^INCAR(?:\..*)?$/i.test(name) || /\.(?:incar|mdp)$/i.test(name)) return "parameters";
  return "files";
};
const issueText = (issue: ReadIssue) => `${issue.project_root || issue.project_id || issue.source || "来源"} · ${issue.error}`;
interface Workspace {
  api: WorkbenchApi;
  root: HTMLElement;
  files: FilePane;
  structure: StructurePane;
  parameters: ParametersPane;
  tasks: TasksPane;
  views: Record<Exclude<View, "results" | "hub">, HTMLElement>;
  path: string;
  fileButtons: Record<string, HTMLButtonElement>;
  modeButtons: Map<FileView, HTMLButtonElement>;
  fileToolbar: HTMLDivElement;
  opening?: Map<string, string>;
}

class Workbench {
  private readonly projects = document.createElement("select");
  private readonly projectPath = document.createElement("span");
  private readonly connection = document.createElement("span");
  private readonly message = document.createElement("div");
  private readonly fileStatus = document.createElement("span");
  private readonly tabs = new Map<View, HTMLButtonElement>();
  private readonly content = document.createElement("div");
  private readonly results = document.createElement("iframe");
  private readonly workspaces = new Map<string, Workspace>();
  private readonly hub: HubPane;
  private readonly availability = document.createElement("p");
  private overview: TaskOverview = { tasks: [] };
  private refreshing: Promise<void> | null = null;
  private refreshTimer: ReturnType<typeof setInterval>;
  private active: Workspace | null = null;
  private view: View = "hub";
  private eventStream: EventSource | null = null;
  private resultKey = "";

  constructor(readonly root: HTMLElement, private catalog: Project[], initialError?: string) {
    root.replaceChildren(); root.className = "wb-shell";
    const header = document.createElement("header"); header.className = "wb-header";
    const title = document.createElement("strong"); title.textContent = "Chem Compute 项目工作台";
    this.projects.setAttribute("aria-label", "当前项目");
    this.projects.onchange = () => this.projects.value ? this.switchProject(this.projects.value) : this.show("hub");
    this.projectPath.className = "wb-project-root"; this.connection.className = "wb-connection";
    const add = document.createElement("button"); add.textContent = "添加项目"; add.onclick = () => { this.show("hub"); this.hub.showAdd(); };
    header.append(title, this.projects, add, this.projectPath, this.connection);
    const navigation = document.createElement("nav"); navigation.className = "wb-tabs"; navigation.setAttribute("aria-label", "项目工作步骤");
    for (const [id, label] of [["hub", "全部项目 / 任务总览"], ["files", "项目文件"], ["tasks", "检查 · 提交 · 跟踪"], ["results", "结果与历史"]] as [View, string][]) {
      const button = document.createElement("button"); button.textContent = label; button.onclick = () => this.show(id);
      this.tabs.set(id, button); navigation.append(button);
    }
    this.fileStatus.className = "wb-file-status"; navigation.append(this.fileStatus);
    this.message.className = "wb-message"; this.message.setAttribute("role", "status"); this.message.hidden = true;
    this.content.className = "wb-content";
    this.results.title = "Chem Compute 现有结果与图表工作区"; this.results.className = "wb-results"; this.results.hidden = true;
    this.hub = new HubPane((project, taskId) => {
      this.switchProject(project.id);
      if (taskId && this.active?.api.project.id === project.id) { this.show("tasks"); void this.active.tasks.selectTask(taskId); }
    }, () => this.refreshHub(), async () => { await this.refreshHub(); });
    this.availability.className = "wb-project-availability"; this.availability.hidden = true;
    root.append(header, navigation, this.message, this.availability, this.hub.node, this.content, this.results);
    window.addEventListener("resize", () => { this.active?.files.resize(); if (this.view === "structure") this.active?.structure.resize(); });
    window.addEventListener("beforeunload", event => { if ([...this.workspaces.values()].some(ws => this.dirty(ws))) { event.preventDefault(); event.returnValue = ""; } });
    this.updateCatalog(catalog);
    const requested = new URL(location.href).searchParams.get("project");
    const requestedTask = new URL(location.href).searchParams.get("task");
    if (requested && catalog.some(project => project.id === requested && project.availability !== "unavailable")) {
      this.switchProject(requested);
      if (requestedTask && this.active) { this.show("tasks"); void this.active.tasks.selectTask(requestedTask); }
    } else this.show("hub");
    this.hub.update(this.catalog, this.overview); this.hub.connection(initialError);
    this.connectEvents();
    void this.refreshHub(); this.refreshTimer = setInterval(() => void this.refreshHub(), 4000);
    window.addEventListener("pagehide", () => { clearInterval(this.refreshTimer); this.eventStream?.close(); }, { once: true });
  }

  private notify = (text: string, error = false): void => {
    this.message.hidden = false; this.message.textContent = text;
    this.message.classList.toggle("wb-message-error", error); this.updateFileStatus();
  };

  private create(project: Project): Workspace {
    const api = new WorkbenchApi(project);
    const root = document.createElement("section"); root.className = "wb-workspace"; root.hidden = true;
    const views = {} as Workspace["views"];
    for (const id of ["files", "structure", "parameters", "tasks"] as const) { const view = document.createElement("section"); view.className = `wb-view wb-view-${id}`; view.hidden = true; root.append(view); views[id] = view; }
    this.content.append(root);
    const modes = document.createElement("nav"); modes.className = "wb-workspace-modes"; modes.setAttribute("aria-label", "文件内容视图");
    const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar wb-editor-toolbar";
    const contentHeader = document.createElement("div"); contentHeader.className = "wb-document-header";
    const browserToggle = document.createElement("button"); browserToggle.className = "wb-browser-toggle";
    contentHeader.append(browserToggle, modes, toolbar);
    const fileHost = document.createElement("div"); fileHost.className = "wb-file-host";
    views.files.append(fileHost);
    const workspace = { api, root, views, path: "", fileToolbar: toolbar, modeButtons: new Map<FileView, HTMLButtonElement>() } as Workspace;
    for (const [mode, label] of [["files", "原文"], ["structure", "结构"], ["parameters", "参数"]] as [FileView, string][]) {
      const button = document.createElement("button"); button.textContent = label;
      button.onclick = () => this.selectMode(workspace, mode);
      workspace.modeButtons.set(mode, button); modes.append(button);
    }
    workspace.structure = new StructurePane(views.structure, api, this.notify, () => {
      void (async () => {
        const path = await workspace.files.chooseProjectFile("structure");
        if (path) await workspace.structure.open(path);
      })();
    });
    workspace.parameters = new ParametersPane(views.parameters, api, this.notify, async () => workspace.files.chooseProjectFile("parameters"));
    workspace.tasks = new TasksPane(views.tasks, api, this.notify, () => this.dirty(workspace), () => {
      if (this.active === workspace) {
        const url = new URL(location.href); workspace.tasks.taskId ? url.searchParams.set("task", workspace.tasks.taskId) : url.searchParams.delete("task"); history.replaceState(null, "", url);
        if (this.view === "results") this.updateResults();
      }
    });
    workspace.files = new FilePane(fileHost, api, this.notify,
      path => { workspace.path = path; workspace.tasks.selectInput(path); if (this.active === workspace) this.updateFileStatus(); },
      (kind, path) => this.openSpecial(workspace, kind, path),
      path => this.previewFile(workspace, path));
    workspace.files.mountScientificViews({ structure: views.structure, parameters: views.parameters });
    workspace.files.mountContentHeader(contentHeader);
    const syncBrowserToggle = () => {
      browserToggle.textContent = workspace.files.browserCollapsed ? "展开目录" : "收起目录";
      browserToggle.setAttribute("aria-expanded", String(!workspace.files.browserCollapsed));
    };
    browserToggle.onclick = () => workspace.files.toggleBrowser();
    workspace.files.browserVisibilityChanged.connect(syncBrowserToggle); syncBrowserToggle();
    workspace.files.drive.documentChanged.connect(() => { if (this.active === workspace) this.updateFileStatus(); });
    const buttons: [string, () => unknown][] = [
      ["保存", () => workspace.files.perform(() => workspace.files.save())],
      ["另存为", () => workspace.files.commands.execute("file-save-as")],
      ["查看磁盘差异", () => workspace.files.perform(() => workspace.files.compareDisk())],
      ["重新读取", () => workspace.files.perform(() => workspace.files.reload())],
      ["记录检查点", () => workspace.files.perform(() => workspace.files.checkpoint("create"))],
      ["恢复检查点", () => workspace.files.perform(() => workspace.files.checkpoint("restore"))],
      ["删除检查点", () => workspace.files.perform(() => workspace.files.checkpoint("delete"))]
    ];
    workspace.fileButtons = Object.fromEntries(buttons.map(([label, action]) => {
      const button = document.createElement("button"); button.textContent = label; button.onclick = () => { void action(); }; toolbar.append(button); return [label, button];
    }));
    this.updateFileStatusFor(workspace);
    void workspace.tasks.refresh();
    return workspace;
  }

  private switchProject(id: string): void {
    const previous = this.workspaces.get(id);
    const project = this.catalog.find(item => item.id === id) || previous?.api.project;
    if (!project) return;
    if (project.availability === "unavailable" && !previous) { this.notify(`项目目录不可用：${project.root} · ${project.error || "Not provided"}`, true); this.projects.value = this.view === "hub" ? "" : this.active?.api.project.id || ""; return; }
    if (previous && previous.api.project.root !== project.root) { this.notify("项目标识对应的目录已变化，已保留原工作区和草稿。请重新添加正确目录并选择其独立项目。", true); return; }
    if (!this.workspaces.has(id)) this.workspaces.set(id, this.create(project));
    this.active = this.workspaces.get(id)!; this.projects.value = id;
    for (const workspace of this.workspaces.values()) workspace.root.hidden = workspace !== this.active;
    const url = new URL(location.href); url.searchParams.set("project", id); url.searchParams.delete("task"); history.replaceState(null, "", url);
    this.message.hidden = true; this.show(this.view === "hub" ? "files" : this.view);
  }

  private show(view: View): void {
    this.view = view;
    for (const [id, button] of this.tabs) button.setAttribute("aria-pressed", String(id === view || id === "files" && isFileView(view)));
    this.hub.node.hidden = view !== "hub"; this.content.hidden = view === "hub" || view === "results"; this.results.hidden = view !== "results";
    this.projects.value = view === "hub" ? "" : this.active?.api.project.id || "";
    if (view === "hub") { const url = new URL(location.href); url.searchParams.delete("project"); url.searchParams.delete("task"); history.replaceState(null, "", url); }
    this.updateAvailability();
    if (!this.active || view === "hub") { this.updateFileStatus(); return; }
    this.active.views.files.hidden = !isFileView(view);
    this.active.views.tasks.hidden = view !== "tasks";
    if (isFileView(view)) {
      this.active.fileToolbar.hidden = view !== "files";
      this.active.files.showMode(view);
      for (const [id, button] of this.active.modeButtons) button.setAttribute("aria-pressed", String(id === view));
      const active = this.active;
      requestAnimationFrame(() => { active.files.resize(); if (view === "structure") active.structure.resize(); });
    }
    if (view === "tasks") void this.active.tasks.refresh();
    if (view === "results") this.updateResults();
    this.updateFileStatus();
  }

  private openSpecial(workspace: Workspace, kind: "structure" | "parameters", path: string): void {
    if (!path) { this.notify("请先选择一个项目文件。"); return; }
    this.show(kind);
    const pane = kind === "structure" ? workspace.structure : workspace.parameters;
    const pending = workspace.opening?.get(kind);
    const fileHash = workspace.files.drive.documentState(path)?.hash;
    if (pending === path || !pending && pane.path === path && (pane.dirty || !pane.needsRefresh && (!fileHash || fileHash === pane.sourceHash))) return;
    workspace.opening ??= new Map(); workspace.opening.set(kind, path);
    void pane.open(path).finally(() => { if (workspace.opening?.get(kind) === path) workspace.opening.delete(kind); });
  }

  private previewFile(workspace: Workspace, path: string): void {
    if (workspace !== this.active) return;
    const kind = preferredFileView(path);
    if (kind === "files") { this.show("files"); workspace.files.openText(path); }
    else this.openSpecial(workspace, kind, path);
  }

  private selectMode(workspace: Workspace, mode: FileView): void {
    const previous = this.view;
    this.show(mode);
    if (previous === mode) return;
    const path = workspace.files.currentPath;
    if (!path) return;
    if (mode === "files") workspace.files.openText(path);
    else if (preferredFileView(path) === mode || /\.(?:gjf|com)$/i.test(path) && mode === "parameters") this.openSpecial(workspace, mode, path);
  }

  private updateResults(): void {
    if (!this.active) return;
    const key = `${this.active.api.project.id}/${this.active.tasks.taskId || ""}`;
    if (this.resultKey === key) return;
    this.resultKey = key;
    const url = new URL("/results/index.html", location.origin);
    url.searchParams.set("api_base", "/"); url.searchParams.set("project", this.active.api.project.id);
    if (this.active.tasks.taskId) url.searchParams.set("task", this.active.tasks.taskId);
    this.results.src = url.toString();
  }

  private dirty(workspace: Workspace): boolean { return workspace.files?.dirty || workspace.structure.dirty || workspace.parameters.dirty; }

  private updateFileStatus(): void {
    if (!this.active || this.view === "hub") this.fileStatus.textContent = "跨项目状态来自已记录观察；进入项目可继续操作";
    else {
    const workspace = this.active;
    this.updateFileStatusFor(workspace);
    if (!isFileView(this.view)) {
      this.fileStatus.textContent = workspace.tasks.taskId ? `当前任务：${workspace.tasks.taskId}` : "";
      this.fileStatus.title = "";
    } else {
    const state = workspace.files.drive.documentState(workspace.path);
    this.fileStatus.textContent = workspace.path ? `${workspace.path} · ${state && !state.hash ? "正在加载版本" : state?.readOnly ? "只读 · 已封存输入或不可写文件" : state?.dirty ? "未保存" : state ? "已保存 · 待检查" : "已选择"}${state?.recordingPending ? " · 版本记录未完成" : ""}${state?.external ? " · 外部版本已变" : ""}` : "未保存草稿仅在浏览器；显式保存后写入真实项目文件";
    this.fileStatus.title = state?.hash ? `加载 / 保存版本 SHA-256 ${state.hash}` : "";
    }
    }
    for (const option of this.projects.options) {
      const project = this.catalog.find(item => item.id === option.value);
      if (!project) continue;
      const ws = this.workspaces.get(option.value);
      option.textContent = projectLabel(project) + (ws && this.dirty(ws) ? " · 未保存" : ""); option.title = project.root;
    }
  }

  private updateFileStatusFor(workspace: Workspace): void {
    const context = workspace.files?.context;
    const canSave = !!context?.canSave;
    const hasContext = !!context;
    const readOnly = hasContext && !canSave;
    const buttons = workspace.fileButtons || {};
    if (buttons["保存"]) buttons["保存"].disabled = !canSave;
    if (buttons["另存为"]) buttons["另存为"].disabled = !hasContext;
    if (buttons["查看磁盘差异"]) buttons["查看磁盘差异"].disabled = !hasContext;
    if (buttons["重新读取"]) buttons["重新读取"].disabled = !hasContext;
    if (buttons["记录检查点"]) buttons["记录检查点"].disabled = !canSave;
    if (buttons["恢复检查点"]) buttons["恢复检查点"].disabled = !canSave;
    if (buttons["删除检查点"]) buttons["删除检查点"].disabled = !hasContext;
    if (buttons["打开结构"]) buttons["打开结构"].disabled = !workspace.files.currentPath;
    if (buttons["打开参数"]) buttons["打开参数"].disabled = !workspace.files.currentPath;
    for (const [label, button] of Object.entries(buttons)) button.title = readOnly && ["保存", "记录检查点", "恢复检查点"].includes(label) ? "该输入已封存，只读；请创建下一轮后修改" : "";
  }

  private updateCatalog(projects: Project[]): void {
    this.catalog = projects;
    for (const project of projects) {
      const workspace = this.workspaces.get(project.id);
      if (workspace?.api.project.root === project.root) Object.assign(workspace.api.project, project);
    }
    // Keep already opened workspaces even if discovery temporarily omits one.
    // Their editors, path and task selection are never reconstructed here.
    const selected = this.view === "hub" ? "" : this.active?.api.project.id || "";
    const existing = new Map(Array.from(this.projects.options).map(option => [option.value, option]));
    const keepUnavailable = (id: string) => { const workspace = this.workspaces.get(id); return !!workspace && (workspace === this.active || this.dirty(workspace)); };
    const all = [{ id: "", name: "全部项目 / 任务总览", root: "" } as Project, ...projects.filter(project => project.availability !== "unavailable" || keepUnavailable(project.id))];
    for (const workspace of this.workspaces.values()) if (keepUnavailable(workspace.api.project.id) && !projects.some(project => project.id === workspace.api.project.id)) all.push({ ...workspace.api.project, availability: "unavailable", error: "本次发现未返回该目录；已保留打开的工作区与草稿" });
    for (const project of all) { const option = existing.get(project.id) || document.createElement("option"); option.value = project.id; option.textContent = project.id ? projectLabel(project) : project.name; option.title = project.root; option.disabled = project.availability === "unavailable" && !this.workspaces.has(project.id); this.projects.append(option); existing.delete(project.id); }
    existing.forEach(option => option.remove()); this.projects.value = selected; this.updateAvailability(); this.updateFileStatus();
  }
  private updateAvailability(): void {
    const project = this.active && this.catalog.find(project => project.id === this.active!.api.project.id);
    const unavailable = this.active && (!project || project.availability === "unavailable" || project.root !== this.active.api.project.root);
    this.availability.hidden = this.view === "hub" || !unavailable;
    this.availability.textContent = unavailable ? `项目目录不可用：${this.active!.api.project.root} · ${project?.error || "本次未发现可访问目录"}。已打开的草稿保留，请先恢复目录。` : "";
    this.projectPath.textContent = this.view === "hub" ? `${this.catalog.filter(project => project.availability !== "unavailable").length} 个可用项目 · 常驻自动发现` : this.active?.api.project.root || "";
    this.projectPath.title = this.view === "hub" ? "" : this.active?.api.project.root || "";
    for (const [id, button] of this.tabs) button.disabled = id !== "hub" && !this.active;
  }
  private refreshHub(): Promise<void> {
    if (this.refreshing) return this.refreshing;
    this.refreshing = (async () => {
      const [catalog, tasks] = await Promise.allSettled([requestJson<ProjectCatalog>("/api/projects"), requestJson<TaskOverview>("/api/tasks")]);
      const failures: string[] = [];
      if (catalog.status === "fulfilled" && Array.isArray(catalog.value.projects)) {
        const issues = catalog.value.catalog_errors || [];
        const projects = [...catalog.value.projects];
        if (issues.length) { failures.push(`项目来源读取未完成：${issues.map(issueText).join("；")}`); for (const old of this.catalog) if (!projects.some(project => project.id === old.id)) projects.push(old); }
        this.updateCatalog(projects);
      }
      else failures.push(`项目列表：${catalog.status === "rejected" ? errorText(catalog.reason) : "响应缺少项目列表"}`);
      if (tasks.status === "fulfilled" && Array.isArray(tasks.value.tasks)) {
        const issues = tasks.value.project_errors || [], globalIssues = issues.filter(issue => !issue.project_id);
        if (globalIssues.length) failures.push(`任务来源读取未完成：${globalIssues.map(issueText).join("；")}`);
        const rows = [...tasks.value.tasks], failedIds = new Set(issues.map(issue => issue.project_id));
        for (const old of this.overview.tasks) if ((globalIssues.length || failedIds.has(old.project_id)) && !rows.some(task => task.project_id === old.project_id && task.project_root === old.project_root && task.task_id === old.task_id)) rows.push(old);
        this.overview = { ...tasks.value, tasks: rows };
      }
      else failures.push(`跨项目任务：${tasks.status === "rejected" ? errorText(tasks.reason) : "响应缺少任务列表"}`);
      this.hub.update(this.catalog, this.overview); this.hub.connection(failures.join(" · ") || undefined);
    })().finally(() => { this.refreshing = null; });
    return this.refreshing;
  }

  private connectEvents(): void {
    const stream = new EventSource("/api/events"); this.eventStream = stream;
    stream.onopen = () => {
      if (this.eventStream !== stream) return;
      this.connection.textContent = "本地服务已连接";
      void this.refreshHub();
      // Reconnect reads fresh snapshots; no editor buffers are reloaded.
      for (const workspace of this.workspaces.values()) {
        void workspace.tasks.refresh(); void workspace.files.browser.model.refresh();
        void workspace.files.drive.refreshDocumentMetadata();
      }
    };
    const dispatch = (event: MessageEvent, type?: string) => {
      if (this.eventStream !== stream) return;
      let data: Record<string, any>;
      try { data = JSON.parse(event.data); } catch { return; }
      const eventType = type || data.type || data.event;
      if (["projects.updated", "task.updated", "operation.updated"].includes(eventType)) void this.refreshHub();
      const workspace = this.workspaces.get(data.project_id);
      if (!workspace) return;
      if (eventType === "file.changed" && typeof data.path === "string") {
        workspace.files.drive.externalChange(data.path, data.hash || data.sha256);
        workspace.structure.externalChange(data.path, data.hash || data.sha256);
        workspace.parameters.externalChange(data.path, data.hash || data.sha256);
        if (workspace === this.active) this.updateFileStatus();
      }
      if (["task.updated", "operation.updated", "file.changed"].includes(eventType)) void workspace.tasks.refresh();
    };
    stream.onmessage = event => dispatch(event);
    for (const name of ["projects.updated", "file.changed", "task.updated", "operation.updated"]) stream.addEventListener(name, event => dispatch(event as MessageEvent, name));
    stream.onerror = () => { if (this.eventStream === stream) this.connection.textContent = `连接中断 / 数据可能过期 · ${new Date().toLocaleTimeString()}`; };
  }
}

async function main(): Promise<void> {
  const root = document.getElementById("workbench-root")!;
  try {
    const response = await fetch("/api/projects", { cache: "no-store" });
    if (!response.ok) throw new Error(`项目列表 HTTP ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data.projects)) throw new Error("项目列表响应缺少 projects。");
    new Workbench(root, data.projects, data.catalog_errors?.length ? data.catalog_errors.map(issueText).join("；") : undefined);
  } catch (error) {
    new Workbench(root, [], errorText(error));
  }
}

void main();
