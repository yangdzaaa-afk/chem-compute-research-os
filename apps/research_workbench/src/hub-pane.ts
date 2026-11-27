import { errorText, HubTask, Project, requestJson, TaskOverview } from "./api";
import { formatDuration, formatLocalTime, formatResource, formatSource, formatStatus, formatText, rawValue } from "./task-presentation";

type Filter = "all" | "running" | "pending" | "failed" | "attention";
const filterLabels: [Filter, string][] = [["all", "全部任务"], ["running", "记录为运行中"], ["pending", "记录为排队 / 待运行"], ["failed", "记录为失败"], ["attention", "需处理"]];
const missing = formatText;
const taskId = (task: HubTask) => task.task_id || task.id || task.logical_task_id;
const taskKey = (task: HubTask) => JSON.stringify([task.project_id, task.project_root, taskId(task)]);
function observation(task: HubTask): Record<string, any> { return task.scheduler || task.scheduler_observation || task.observation || {}; }
function hasSchedulerEvidence(task: HubTask): boolean {
  const record = observation(task), known = (value: unknown) => value !== undefined && value !== null && value !== "" && value !== "Not provided";
  return (Array.isArray(task.job_ids) && task.job_ids.length > 0) || known(task.job_id) || known(record.job_id) || known(record.observed_at || record.updated_at || task.observed_at)
    || known(record.state || record.scheduler_state);
}
function categories(task: HubTask): Filter[] {
  const record = observation(task), schedulerState = record.state || record.scheduler_state;
  const state = String(schedulerState && schedulerState !== "Not provided" ? schedulerState : task.status || task.stage || task.phase || "").split("+")[0].toLowerCase();
  const result: Filter[] = [];
  if (["running", "completing", "r", "cg"].includes(state)) result.push("running");
  if (["pending", "queued", "submitted", "prepared", "preparing", "pd", "configuring"].includes(state)) result.push("pending");
  if (["failed", "failure", "timeout", "out_of_memory", "node_fail", "boot_fail", "cancelled", "f", "to", "oom", "nf"].includes(state)) result.push("failed");
  if (task.submission_uncertain || task.check_stale || hasSchedulerEvidence(task) && (task.stale === true || record.stale === true || task.monitor?.stale === true) || task.blockers?.length || task.configuration_blockers?.length || ["blocked", "uncertain", "attention", "needs_attention"].includes(state)) result.push("attention");
  return result;
}
export function projectLabel(project: Project): string {
  const pieces = project.root.replace(/\/+$/, "").split("/"); pieces.pop();
  return `${project.name} · ${pieces.join("/") || "/"}${project.availability === "unavailable" ? " · 不可用" : ""}`;
}
const taskTime = (task: HubTask) => String(task.updated_at || task.modified_at || task.created_at || observation(task).observed_at || "");

/** Read-only cross-project projection. Workspace instances remain owned by
 * Workbench, and every navigation uses both project and task identity. */
export class HubPane {
  readonly node = document.createElement("section");
  private readonly addDetails = document.createElement("details");
  private readonly path = document.createElement("input");
  private readonly addResult = document.createElement("p");
  private readonly search = document.createElement("input");
  private readonly summary = document.createElement("div");
  private readonly projectsNode = document.createElement("div");
  private readonly tasksNode = document.createElement("div");
  private readonly status = document.createElement("p");
  private readonly errors = document.createElement("div");
  private readonly filters = new Map<Filter, HTMLButtonElement>();
  private projects: Project[] = [];
  private overview: TaskOverview = { tasks: [] };
  private filter: Filter = "all";
  private signature = "";
  private unavailableOpen = false;
  private historicalTasksOpen = false;
  private readError = "";

  constructor(readonly open: (project: Project, taskId?: string) => void, readonly refresh: () => Promise<void>, readonly added: (project: Project) => Promise<void>) {
    this.node.className = "wb-hub"; this.node.setAttribute("aria-label", "全部项目与任务总览");
    const heading = document.createElement("h1"); heading.textContent = "全部项目 / 运行中任务";
    const hint = document.createElement("p"); hint.className = "wb-help"; hint.textContent = "Agent 新建的项目会自动出现在这里；也可添加本机已有目录。状态来自已记录的调度器观察，采样时间在各任务中列出。项目文件、未保存草稿和任务历史保持独立。";
    const toolbar = document.createElement("div"); toolbar.className = "wb-hub-toolbar";
    this.search.type = "search"; this.search.placeholder = "搜索项目、路径、任务或引擎"; this.search.setAttribute("aria-label", "搜索全部项目与任务"); this.search.oninput = () => this.render(true);
    const reload = document.createElement("button"); reload.textContent = "刷新总览"; reload.onclick = () => void refresh();
    const add = document.createElement("button"); add.textContent = "添加本地项目"; add.onclick = () => this.showAdd(); toolbar.append(this.search, reload, add);
    const addTitle = document.createElement("summary"); addTitle.textContent = "添加本机已有目录";
    const form = document.createElement("form"); form.className = "wb-hub-add";
    const label = document.createElement("label"); label.textContent = "项目绝对路径"; this.path.placeholder = "/Users/…/项目目录"; this.path.required = true; this.path.setAttribute("aria-label", "添加项目绝对路径"); label.append(this.path);
    const submit = document.createElement("button"); submit.type = "submit"; submit.textContent = "添加目录";
    this.addResult.setAttribute("role", "status");
    form.onsubmit = event => {
      event.preventDefault(); if (!this.path.value.trim()) return;
      submit.disabled = true; this.addResult.textContent = "正在读取并登记该目录…";
      void requestJson<{ project: Project; status: string }>("/api/projects", "POST", { path: this.path.value.trim() }).then(async response => {
        if (!response.project) throw new Error("添加项目的响应没有返回项目记录。");
        await this.added(response.project); this.addResult.textContent = `${response.status === "already_mounted" ? "项目已在总览中" : "已添加项目"}：${response.project.root}`; this.path.value = "";
      }).catch(error => { this.addResult.textContent = errorText(error); }).finally(() => { submit.disabled = false; });
    };
    form.append(label, submit); this.addDetails.append(addTitle, form, this.addResult);
    this.summary.className = "wb-hub-counts";
    for (const [key, label] of filterLabels) { const button = document.createElement("button"); button.onclick = () => { this.filter = key; this.render(true); }; button.textContent = label; this.filters.set(key, button); this.summary.append(button); }
    this.status.className = "wb-hub-status"; this.status.setAttribute("role", "status");
    this.errors.className = "wb-hub-errors";
    const taskHeading = document.createElement("h2"); taskHeading.textContent = "跨项目任务 · 已记录状态";
    const projectHeading = document.createElement("h2"); projectHeading.textContent = "项目与最近任务";
    this.projectsNode.className = "wb-hub-projects"; this.tasksNode.className = "wb-hub-tasks";
    this.node.append(heading, hint, toolbar, this.addDetails, this.status, this.summary, this.errors, taskHeading, this.tasksNode, projectHeading, this.projectsNode);
  }
  showAdd(): void { this.addDetails.open = true; requestAnimationFrame(() => this.path.focus()); }
  update(projects: Project[], overview: TaskOverview): void { this.projects = projects; this.overview = overview; this.render(); }
  connection(error?: string): void { this.readError = error || ""; this.status.textContent = error ? `读取未完成，保留上次总览：${error}` : `自动发现已启用 · 每 4 秒刷新 · 最近读取 ${formatLocalTime(this.overview.observed_at)}`; this.status.title = rawValue(this.overview.observed_at) || ""; this.status.classList.toggle("wb-hub-stale", !!error); this.render(); }

  private render(force = false): void {
    const signature = JSON.stringify([this.projects, this.overview, this.filter, this.search.value, this.readError]);
    if (!force && signature === this.signature) return; this.signature = signature;
    const focused = (document.activeElement as HTMLElement)?.dataset?.hubKey;
    const query = this.search.value.trim().toLocaleLowerCase(), contains = (value: string) => !query || value.toLocaleLowerCase().includes(query);
    const available = (task: HubTask) => this.projects.some(project => project.id === task.project_id && project.root === task.project_root && project.availability !== "unavailable");
    const liveTasks = this.overview.tasks.filter(available);
    const counts = Object.fromEntries(filterLabels.map(([key]) => [key, key === "all" ? liveTasks.length : liveTasks.filter(task => categories(task).includes(key)).length]));
    for (const [key, button] of this.filters) { button.textContent = `${filterLabels.find(item => item[0] === key)![1]} ${counts[key]}`; button.setAttribute("aria-pressed", String(this.filter === key)); }
    this.errors.replaceChildren();
    if (this.overview.project_errors?.length) {
      const details = document.createElement("details"), title = document.createElement("summary"); title.textContent = `${this.overview.project_errors.length} 项任务来源读取未完成`; details.append(title);
      for (const error of this.overview.project_errors) { const note = document.createElement("p"); note.textContent = `任务来源读取失败：${error.project_root || error.project_id || error.source || "来源"} · ${error.error}`; details.append(note); } this.errors.append(details);
    }
    this.tasksNode.replaceChildren();
    const sorted = [...this.overview.tasks].sort((a, b) => {
      const priority = (task: HubTask) => { const type = categories(task); return type.includes("running") ? 0 : type.includes("pending") ? 1 : type.includes("attention") ? 2 : type.includes("failed") ? 3 : 4; };
      return priority(a) - priority(b) || taskTime(b).localeCompare(taskTime(a));
    });
    const matches = sorted.filter(task => (this.filter === "all" || categories(task).includes(this.filter)) && contains([task.project_name, task.project_root, task.title, taskId(task), task.engine].join(" ")));
    for (const task of matches.filter(available)) this.tasksNode.append(this.taskCard(task));
    if (!this.tasksNode.childElementCount) { const note = document.createElement("p"); note.className = "wb-hub-empty"; note.textContent = this.readError ? "本次读取未完成，尚不能确定项目或任务是否为空。可刷新重试，已打开的草稿继续保留。" : this.projects.length ? this.overview.project_errors?.length ? "可读取项目中暂无匹配任务；上方列出了未完成的项目读取。" : "暂无匹配任务。进入项目可查看文件或准备新计算。" : "尚未发现项目。添加本机已有目录后即可使用，Agent 的新项目也会自动出现。"; this.tasksNode.append(note); }
    const historical = matches.filter(task => !available(task));
    if (historical.length) { const details = document.createElement("details"), title = document.createElement("summary"); title.textContent = `不可用项目中的已记录任务 ${historical.length} 项`; details.open = this.historicalTasksOpen || !!query; details.ontoggle = () => { this.historicalTasksOpen = details.open; }; details.append(title); historical.forEach(task => details.append(this.taskCard(task))); this.tasksNode.append(details); }
    this.projectsNode.replaceChildren();
    const unavailable = document.createElement("details"), unavailableTitle = document.createElement("summary"); unavailableTitle.textContent = `不可用目录 / 历史项目 ${this.projects.filter(project => project.availability === "unavailable").length} 项`; unavailable.open = this.unavailableOpen || !!query; unavailable.ontoggle = () => { this.unavailableOpen = unavailable.open; }; unavailable.append(unavailableTitle); unavailable.className = "wb-hub-unavailable-projects";
    const projectTime = (project: Project) => this.overview.tasks.filter(task => task.project_id === project.id && task.project_root === project.root).map(taskTime).sort().slice(-1)[0] || "";
    for (const project of this.projects.filter(item => contains(`${item.name} ${item.root}`)).sort((a, b) => projectTime(b).localeCompare(projectTime(a)))) {
      const card = document.createElement("article"); card.className = "wb-hub-project"; card.dataset.projectId = project.id; card.dataset.projectRoot = project.root;
      const button = document.createElement("button"); button.className = "wb-hub-project-open"; button.textContent = projectLabel(project); button.title = project.root; button.dataset.hubKey = `project:${project.id}:${project.root}`;
      button.onclick = () => this.open(project); button.disabled = project.availability === "unavailable";
      const root = document.createElement("p"); root.className = "wb-hub-root"; root.textContent = project.root; root.title = project.root; card.append(button, root);
      if (project.availability === "unavailable") { const error = document.createElement("p"); error.className = "wb-hub-unavailable"; error.textContent = `目录不可用：${project.error || project.blockers?.join(" · ") || "Not provided"}`; card.append(error); }
      const latest = [...this.overview.tasks].filter(task => task.project_id === project.id && task.project_root === project.root).sort((a, b) => taskTime(b).localeCompare(taskTime(a))).slice(0, 3);
      if (!latest.length) { const note = document.createElement("p"); note.textContent = this.readError || project.availability === "unavailable" || this.overview.project_errors?.some(error => error.project_id === project.id) ? "任务历史本次未能读取。" : "暂无已登记任务"; card.append(note); }
      for (const task of latest) { const link = document.createElement("button"); link.className = "wb-hub-recent-task"; link.textContent = `${task.title || taskId(task)} · ${missing(task.engine)} · ${formatStatus(task.status || task.stage || task.phase)}`; link.title = rawValue(task.status || task.stage || task.phase) || ""; link.dataset.hubKey = `recent:${taskKey(task)}`; link.onclick = () => this.open(project, taskId(task)); link.disabled = project.availability === "unavailable"; card.append(link); }
      (project.availability === "unavailable" ? unavailable : this.projectsNode).append(card);
    }
    if (unavailable.childElementCount > 1) this.projectsNode.append(unavailable);
    if (focused) [...this.node.querySelectorAll<HTMLElement>("[data-hub-key]")].find(node => node.dataset.hubKey === focused)?.focus({ preventScroll: true });
  }
  private taskCard(task: HubTask): HTMLElement {
    const card = document.createElement("article"); card.className = "wb-hub-task"; card.dataset.projectId = task.project_id; card.dataset.projectRoot = task.project_root; card.dataset.taskId = taskId(task);
    const title = document.createElement("button"); title.className = "wb-hub-task-open"; title.textContent = `${task.title || taskId(task)} · ${missing(task.engine)}`; title.dataset.hubKey = taskKey(task);
    const project = this.projects.find(item => item.id === task.project_id && item.root === task.project_root);
    title.onclick = () => { if (project) this.open(project, taskId(task)); }; title.disabled = !project || project.availability === "unavailable";
    const source = document.createElement("p"); source.className = "wb-hub-root"; source.textContent = `${task.project_name || project?.name || task.project_id} · ${task.project_root}`; source.title = task.project_root;
    const record = observation(task), schedulerEvidence = hasSchedulerEvidence(task), unsubmitted = !schedulerEvidence && !task.submission_uncertain && ["prepared", "preparing", "draft", "checked"].includes(String(task.stage || task.phase || task.status));
    const stage = task.stage || task.phase || task.status;
    const requested = record.requested || record.requested_resources || task.resources, allocated = record.allocated || record.allocated_resources;
    const qualification = task.scientific_qualification || task.qualification_ceiling || task.qualification;
    const values: [string, unknown, unknown?][] = [
      ["状态", formatStatus(stage), stage], ["调度器 / 作业", unsubmitted ? "尚未提交 / 尚无调度器采样" : schedulerEvidence ? [formatStatus(record.state || record.scheduler_state || task.scheduler_state), record.job_id || task.job_id || task.job_ids].map(missing).join(" / ") : "尚无已记录作业 / 尚无调度器采样", { state: record.state || record.scheduler_state || task.scheduler_state, job_id: record.job_id || task.job_id || task.job_ids }],
      ["最近更新", formatLocalTime(task.updated_at), task.updated_at],
      ["申请 / 分配资源", `${formatResource(requested)} / ${formatResource(allocated)}`, { requested, allocated }],
      ["运行时长 / 时限", [formatDuration(record.elapsed ?? record.run_time), formatDuration(record.time_limit)].map(missing).join(" / "), { elapsed: record.elapsed ?? record.run_time, time_limit: record.time_limit }],
      ["采样时间", [formatSource(record.source || task.state_source), formatLocalTime(record.observed_at || record.updated_at)].map(missing).join(" / "), { source: record.source || task.state_source, observed_at: record.observed_at || record.updated_at }],
      ["输入 / 科学资格", [task.input_revision, qualification ? formatStatus(qualification) : task.scientific_qualification_passed === undefined ? undefined : task.scientific_qualification_passed ? "已记录通过" : "未记录通过"].map(missing).join(" / "), { input_revision: task.input_revision, scientific_qualification: qualification, scientific_qualification_passed: task.scientific_qualification_passed }]
    ];
    const fields = document.createElement("dl");
    for (const [key, value, original] of values) { const term = document.createElement("dt"), text = document.createElement("dd"); term.textContent = key; text.textContent = missing(value); const detail = rawValue(original ?? value); if (detail && detail !== text.textContent) text.title = detail; fields.append(term, text); }
    card.append(title, source, fields);
    if (categories(task).includes("attention")) { const attention = document.createElement("p"); attention.className = "wb-hub-attention"; attention.textContent = `需处理${schedulerEvidence && (record.stale === true || task.stale === true || task.monitor?.stale) ? " · 观察已过期" : ""}${task.submission_uncertain ? " · 提交待核对" : ""}${task.blockers?.length ? " · " + task.blockers.join(" · ") : ""}`; card.append(attention); }
    const failure = task.failure || task.diagnostics || record.error || record.reason;
    if (failure) { const note = document.createElement("p"); note.textContent = `原因 / 诊断：${missing(failure)}`; note.title = rawValue(failure) || ""; card.append(note); }
    return card;
  }
}
