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
import { Project, WorkbenchApi, errorText } from "./api";

type View = "files" | "structure" | "parameters" | "tasks" | "results";
interface Workspace {
  api: WorkbenchApi;
  root: HTMLElement;
  files: FilePane;
  structure: StructurePane;
  parameters: ParametersPane;
  tasks: TasksPane;
  views: Record<Exclude<View, "results">, HTMLElement>;
  path: string;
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
  private active: Workspace | null = null;
  private view: View = "files";
  private eventStream: EventSource | null = null;
  private resultKey = "";

  constructor(readonly root: HTMLElement, readonly catalog: Project[]) {
    root.replaceChildren(); root.className = "wb-shell";
    const header = document.createElement("header"); header.className = "wb-header";
    const title = document.createElement("strong"); title.textContent = "Chem Compute 项目工作台";
    this.projects.setAttribute("aria-label", "当前项目");
    for (const project of catalog) { const option = document.createElement("option"); option.value = project.id; option.textContent = project.name; this.projects.append(option); }
    this.projects.onchange = () => this.switchProject(this.projects.value);
    this.projectPath.className = "wb-project-root"; this.connection.className = "wb-connection";
    header.append(title, this.projects, this.projectPath, this.connection);
    const navigation = document.createElement("nav"); navigation.className = "wb-tabs"; navigation.setAttribute("aria-label", "项目工作步骤");
    for (const [id, label] of [["files", "项目文件"], ["structure", "结构"], ["parameters", "参数"], ["tasks", "检查 · 提交 · 跟踪"], ["results", "结果与历史"]] as [View, string][]) {
      const button = document.createElement("button"); button.textContent = label; button.onclick = () => this.show(id);
      this.tabs.set(id, button); navigation.append(button);
    }
    this.fileStatus.className = "wb-file-status"; navigation.append(this.fileStatus);
    this.message.className = "wb-message"; this.message.setAttribute("role", "status"); this.message.hidden = true;
    this.content.className = "wb-content";
    this.results.title = "Chem Compute 现有结果与图表工作区"; this.results.className = "wb-results"; this.results.hidden = true;
    root.append(header, navigation, this.message, this.content, this.results);
    window.addEventListener("resize", () => this.active?.files.resize());
    window.addEventListener("beforeunload", event => { if ([...this.workspaces.values()].some(ws => this.dirty(ws))) { event.preventDefault(); event.returnValue = ""; } });
    const requested = new URL(location.href).searchParams.get("project");
    this.switchProject(catalog.some(p => p.id === requested) ? requested! : catalog[0].id);
    this.connectEvents();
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
    const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar";
    const fileHost = document.createElement("div"); fileHost.className = "wb-file-host";
    views.files.append(toolbar, fileHost);
    const workspace = { api, root, views, path: "" } as Workspace;
    workspace.structure = new StructurePane(views.structure, api, this.notify);
    workspace.parameters = new ParametersPane(views.parameters, api, this.notify);
    workspace.tasks = new TasksPane(views.tasks, api, this.notify, () => this.dirty(workspace), () => { if (this.active === workspace && this.view === "results") this.updateResults(); });
    workspace.files = new FilePane(fileHost, api, this.notify,
      path => { workspace.path = path; workspace.tasks.selectInput(path); if (this.active === workspace) this.updateFileStatus(); },
      (kind, path) => this.openSpecial(workspace, kind, path));
    workspace.files.drive.documentChanged.connect(() => { if (this.active === workspace) this.updateFileStatus(); });
    const buttons: [string, () => unknown][] = [
      ["保存", () => workspace.files.perform(() => workspace.files.save())],
      ["另存为", () => workspace.files.commands.execute("file-save-as")],
      ["查看磁盘差异", () => workspace.files.perform(() => workspace.files.compareDisk())],
      ["重新读取", () => workspace.files.perform(() => workspace.files.reload())],
      ["记录检查点", () => workspace.files.perform(() => workspace.files.checkpoint("create"))],
      ["恢复检查点", () => workspace.files.perform(() => workspace.files.checkpoint("restore"))],
      ["删除检查点", () => workspace.files.perform(() => workspace.files.checkpoint("delete"))],
      ["打开结构", () => this.openSpecial(workspace, "structure", workspace.path)],
      ["打开参数", () => this.openSpecial(workspace, "parameters", workspace.path)]
    ];
    for (const [label, action] of buttons) { const button = document.createElement("button"); button.textContent = label; button.onclick = () => { void action(); }; toolbar.append(button); }
    void workspace.tasks.refresh();
    return workspace;
  }

  private switchProject(id: string): void {
    const project = this.catalog.find(item => item.id === id);
    if (!project) return;
    if (!this.workspaces.has(id)) this.workspaces.set(id, this.create(project));
    this.active = this.workspaces.get(id)!; this.projects.value = id;
    for (const workspace of this.workspaces.values()) workspace.root.hidden = workspace !== this.active;
    this.projectPath.textContent = project.root; this.projectPath.title = project.root;
    const url = new URL(location.href); url.searchParams.set("project", id); history.replaceState(null, "", url);
    this.message.hidden = true; this.show(this.view);
  }

  private show(view: View): void {
    this.view = view;
    for (const [id, button] of this.tabs) button.setAttribute("aria-pressed", String(id === view));
    if (!this.active) return;
    for (const [id, host] of Object.entries(this.active.views)) host.hidden = id !== view;
    this.content.hidden = view === "results"; this.results.hidden = view !== "results";
    if (view === "files") requestAnimationFrame(() => this.active?.files.resize());
    if (view === "structure") requestAnimationFrame(() => this.active?.structure.resize());
    if (view === "tasks") void this.active.tasks.refresh();
    if (view === "results") this.updateResults();
    this.updateFileStatus();
  }

  private openSpecial(workspace: Workspace, kind: "structure" | "parameters", path: string): void {
    if (!path) { this.notify("请先选择一个项目文件。"); return; }
    this.show(kind);
    if (kind === "structure") void workspace.structure.open(path);
    else void workspace.parameters.open(path);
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
    if (!this.active) return;
    const workspace = this.active;
    const state = workspace.files.drive.documentState(workspace.path);
    this.fileStatus.textContent = workspace.path ? `${workspace.path} · ${state && !state.hash ? "正在加载版本" : state?.readOnly ? "只读 · 已封存输入或不可写文件" : state?.dirty ? "未保存" : state ? "已保存 · 待检查" : "已选择"}${state?.recordingPending ? " · 版本记录未完成" : ""}${state?.external ? " · 外部版本已变" : ""}` : "未保存草稿仅在浏览器；显式保存后写入真实项目文件";
    this.fileStatus.title = state?.hash ? `加载 / 保存版本 SHA-256 ${state.hash}` : "";
    for (const option of this.projects.options) {
      const project = this.catalog.find(item => item.id === option.value)!;
      const ws = this.workspaces.get(option.value);
      option.textContent = project.name + (ws && this.dirty(ws) ? " · 未保存" : "");
    }
  }

  private connectEvents(): void {
    const stream = new EventSource("/api/events"); this.eventStream = stream;
    stream.onopen = () => {
      if (this.eventStream !== stream) return;
      this.connection.textContent = "本地服务已连接";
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
      const workspace = this.workspaces.get(data.project_id);
      if (!workspace) return;
      const eventType = type || data.type || data.event;
      if (eventType === "file.changed" && typeof data.path === "string") {
        workspace.files.drive.externalChange(data.path, data.hash || data.sha256);
        workspace.structure.externalChange(data.path, data.hash || data.sha256);
        workspace.parameters.externalChange(data.path, data.hash || data.sha256);
        if (workspace === this.active) this.updateFileStatus();
      }
      if (["task.updated", "operation.updated", "file.changed"].includes(eventType)) void workspace.tasks.refresh();
    };
    stream.onmessage = event => dispatch(event);
    for (const name of ["file.changed", "task.updated", "operation.updated"]) stream.addEventListener(name, event => dispatch(event as MessageEvent, name));
    stream.onerror = () => { if (this.eventStream === stream) this.connection.textContent = `连接中断 / 数据可能过期 · ${new Date().toLocaleTimeString()}`; };
  }
}

async function main(): Promise<void> {
  const root = document.getElementById("workbench-root")!;
  try {
    const response = await fetch("/api/projects", { cache: "no-store" });
    if (!response.ok) throw new Error(`项目列表 HTTP ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data.projects) || !data.projects.length) throw new Error("尚未登记项目。请使用 chem-compute workbench start --project <项目绝对路径> 启动。");
    new Workbench(root, data.projects);
  } catch (error) {
    root.textContent = `无法连接本地项目工作台：${errorText(error)}。请核查服务是否启动；原项目文件保持在所选项目目录。`;
  }
}

void main();
