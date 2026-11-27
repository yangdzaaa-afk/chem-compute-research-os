import { InputDialog } from "@jupyterlab/apputils";
import { WorkbenchApi, errorText } from "./api";
import { formatDuration, formatLocalTime, formatMonitor, formatResource, formatSource, formatStatus, formatText, rawValue } from "./task-presentation";

type Task = Record<string, any>;
const actions = [
  ["check", "检查已保存输入"], ["prepare", "准备新运行"], ["submit", "提交"],
  ["status", "查询状态"], ["logs", "读取日志"], ["reconcile", "核对提交"],
  ["collect", "回收"], ["analyze", "分析"], ["recover", "恢复 / 下一轮"], ["cancel", "取消作业"]
] as const;
const missing = formatText;

export class TasksPane {
  private tasks: Task[] = [];
  private selectedId: string | null = null;
  private loadSequence = 0;
  private operationSequence = 0;
  private operationTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly list = document.createElement("nav");
  private readonly detail = document.createElement("div");
  private readonly operation = document.createElement("pre");
  private readonly argumentsEditor = document.createElement("textarea");
  private readonly engine = document.createElement("select");
  private readonly input = document.createElement("input");
  private readonly config = document.createElement("div");

  constructor(
    readonly host: HTMLElement, readonly api: WorkbenchApi,
    readonly notify: (text: string, error?: boolean) => void,
    readonly dirty: () => boolean, readonly selectResult: (taskId: string | null) => void
  ) {
    host.classList.add("wb-tasks-pane"); this.list.className = "wb-task-list";
    this.list.setAttribute("aria-label", "项目任务");
    const body = document.createElement("section"); body.className = "wb-task-body";
    const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar";
    const refresh = document.createElement("button"); refresh.textContent = "刷新任务"; refresh.onclick = () => void this.refresh();
    toolbar.append(refresh);
    const create = document.createElement("details");
    const summary = document.createElement("summary"); summary.textContent = "从项目输入创建任务";
    for (const id of ["vasp", "gaussian", "gromacs", "ml"]) { const option = document.createElement("option"); option.value = id; option.textContent = id; this.engine.append(option); }
    this.engine.setAttribute("aria-label", "新任务引擎");
    this.input.placeholder = "项目输入相对路径"; this.input.setAttribute("aria-label", "任务输入相对路径");
    const newTask = document.createElement("button"); newTask.textContent = "检查并准备任务";
    newTask.onclick = () => void this.createTask();
    create.append(summary, this.engine, this.input, newTask);
    const argumentDetails = document.createElement("details");
    const argumentSummary = document.createElement("summary"); argumentSummary.textContent = "操作参数与现有配置";
    const hint = document.createElement("p"); hint.textContent = "填写该引擎现有准备/运行参数和允许的资源；服务沿用启动时选择的 backend/profile 和项目范围。空对象沿用任务已有配置，未声明的科学参数不会自动生成。";
    this.argumentsEditor.value = "{}"; this.argumentsEditor.spellcheck = false; this.argumentsEditor.className = "wb-action-arguments";
    this.argumentsEditor.setAttribute("aria-label", "任务操作参数 JSON");
    argumentDetails.append(argumentSummary, hint, this.config, this.argumentsEditor);
    argumentDetails.ontoggle = () => { if (argumentDetails.open && !this.config.childElementCount) void this.loadConfig(); };
    this.operation.className = "wb-operation"; this.operation.setAttribute("aria-live", "polite"); this.operation.hidden = true;
    body.append(toolbar, create, argumentDetails, this.detail, this.operation);
    host.append(this.list, body);
  }

  selectInput(path: string): void { this.input.value = path; if (/\.(?:gjf|com)$/i.test(path)) this.engine.value = "gaussian"; else if (/\.tpr$/i.test(path)) this.engine.value = "gromacs"; }
  get taskId(): string | null { return this.selectedId; }
  async selectTask(id: string): Promise<void> { this.selectedId = id; await this.refresh(); this.selectResult(this.selectedId); }

  async refresh(): Promise<void> {
    const sequence = ++this.loadSequence;
    try {
      const result = await this.api.get<{ tasks: Task[] } | Task[]>("tasks");
      if (sequence !== this.loadSequence) return;
      this.tasks = Array.isArray(result) ? result : result.tasks || [];
      if (this.selectedId && !this.tasks.some(task => this.id(task) === this.selectedId)) this.selectedId = null;
      this.render();
    } catch (error) { this.notify(`任务读取失败（保留已显示记录）：${errorText(error)}`, true); }
  }

  private id(task: Task): string { return task.task_id || task.id || task.logical_task_id; }

  private render(): void {
    this.list.replaceChildren();
    if (!this.tasks.length) { const note = document.createElement("p"); note.textContent = "本项目尚无已登记任务。文件编辑不需要先创建任务。"; this.list.append(note); }
    for (const task of this.tasks) {
      const button = document.createElement("button"); button.type = "button";
      button.dataset.taskId = this.id(task);
      button.textContent = `${task.title || this.id(task)} · ${task.engine || "未提供"} · ${formatStatus(task.status || task.phase)}`;
      button.title = rawValue(task.status || task.phase) || "";
      button.setAttribute("aria-pressed", String(this.id(task) === this.selectedId));
      button.onclick = () => { this.selectedId = this.id(task); this.selectResult(this.selectedId); this.render(); };
      this.list.append(button);
    }
    this.detail.replaceChildren();
    const task = this.tasks.find(item => this.id(item) === this.selectedId);
    if (!task) { const note = document.createElement("p"); note.textContent = "选择一项任务查看输入版本、调度器证据、日志、回收和分析。"; this.detail.append(note); return; }
    const heading = document.createElement("h2"); heading.textContent = task.title || this.id(task);
    const stages = document.createElement("div"); stages.className = "wb-task-stages";
    this.addFields(stages, [
      ["输入版本", task.input_revision], ["检查", task.check_stale ? "已过期 · 待检查" : formatStatus(task.check?.status || task.check_status), task.check?.status || task.check_status],
      ["运行阶段", formatStatus(task.phase || task.status), task.phase || task.status], ["解析状态", formatStatus(task.analysis?.status || task.parse_status), task.analysis?.status || task.parse_status],
      ["科学资格", formatStatus(task.scientific_qualification || task.qualification_ceiling || task.qualification), task.scientific_qualification || task.qualification_ceiling || task.qualification],
      ["计算 / 运行标识", task.calculation_id || task.run_id], ["输入文件哈希", task.input_files || task.input_hashes]
    ]);
    const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar";
    const allowed = Array.isArray(task.available_actions) ? task.available_actions : null;
    for (const [action, label] of actions) {
      const button = document.createElement("button"); button.textContent = label;
      const reason = allowed && !allowed.includes(action) ? "该任务当前不提供此操作。"
        : action === "submit" && task.can_submit !== true ? "需要针对精确已保存输入的有效检查记录。"
        : action === "submit" && task.submission_uncertain ? "提交结果待确认；请先核对原提交。" : "";
      button.disabled = !!reason; if (reason) button.title = reason;
      if (action === "cancel") button.className = "wb-danger";
      button.onclick = () => void this.act(task, action); toolbar.append(button);
    }
    const observation = task.scheduler || task.scheduler_observation || task.observation || {};
    const scheduler = document.createElement("section"); const schedulerTitle = document.createElement("h3"); schedulerTitle.textContent = "真实调度器观察"; scheduler.append(schedulerTitle);
    this.addFields(scheduler, [
      ["集群 / 作业号", [observation.cluster || task.cluster, observation.job_id || task.job_id].map(missing).join(" / ")],
      ["状态 / 原因", [formatStatus(observation.state || observation.scheduler_state || task.scheduler_state), observation.reason].map(missing).join(" / "), { state: observation.state || observation.scheduler_state || task.scheduler_state, reason: observation.reason }],
      ["来源 / 采样时间", [formatSource(observation.source), formatLocalTime(observation.observed_at || observation.updated_at)].join(" / "), { source: observation.source, observed_at: observation.observed_at || observation.updated_at }],
      ["观察活性", observation.stale ? "已过期（保留上次观察）" : observation.stale === false ? "按最近采样记录" : "未提供"],
      ["监控服务 / 期限", formatMonitor(task.monitor), task.monitor],
      ["分区 / 节点", [observation.partition, observation.nodes || observation.node_list].map(missing).join(" / ")],
      ["申请资源", observation.requested || observation.requested_resources || task.resources],
      ["已分配资源", observation.allocated || observation.allocated_resources],
      ["已观测用量", observation.used || observation.usage || observation.observed_usage],
      ["提交 / 开始 / 结束时间", [observation.submit_time, observation.start_time, observation.end_time].map(formatLocalTime).join(" / "), { submit_time: observation.submit_time, start_time: observation.start_time, end_time: observation.end_time }],
      ["运行时长 / 时限", [formatDuration(observation.elapsed ?? observation.run_time), formatDuration(observation.time_limit)].join(" / "), { elapsed: observation.elapsed ?? observation.run_time, time_limit: observation.time_limit }],
      ["退出码", observation.exit_code], ["程序进度及来源", task.progress || observation.progress],
      ["失败诊断", task.failure || task.diagnostics || observation.error]
    ]);
    const logs = document.createElement("section"); const logsTitle = document.createElement("h3"); logsTitle.textContent = "日志与产物";
    const logRecord = task.logs && typeof task.logs === "object" ? task.logs : {};
    const logText = document.createElement("pre"); logText.textContent = missing(logRecord.text ?? logRecord.log_tail ?? (typeof task.logs === "string" ? task.logs : task.log_tail));
    const logDetails = document.createElement("details"), logSummary = document.createElement("summary"); logSummary.textContent = "日志来源"; logDetails.append(logSummary);
    this.addFields(logDetails, [
      ["来源", formatSource(logRecord.source), logRecord.source], ["采样时间", formatLocalTime(logRecord.observed_at), logRecord.observed_at],
      ["显示范围", logRecord.truncated === true ? "仅显示日志末尾" : logRecord.truncated === false ? "完整日志" : "未提供"],
    ]);
    const artifactText = document.createElement("pre"); artifactText.textContent = JSON.stringify(task.artifacts || task.outputs || [], null, 2);
    logs.append(logsTitle, logText, logDetails, artifactText);
    const history = document.createElement("details"); const summary = document.createElement("summary"); summary.textContent = "任务历史与输入 / 输出来源";
    const historyText = document.createElement("pre"); history.append(summary, historyText);
    history.ontoggle = () => { if (history.open) void this.api.get<unknown>("tasks", `${this.id(task)}/history`).then(value => { historyText.textContent = JSON.stringify(value, null, 2); }).catch(error => { historyText.textContent = errorText(error); }); };
    const blockers = document.createElement("pre"); blockers.textContent = [...(task.blockers || []), ...(task.configuration_blockers || [])].join("\n"); blockers.hidden = !blockers.textContent;
    this.detail.append(heading, stages, blockers, toolbar, scheduler, logs, history);
  }

  private addFields(host: HTMLElement, fields: [string, unknown, unknown?][]): void {
    const list = document.createElement("dl");
    for (const [label, value, original] of fields) { const term = document.createElement("dt"); term.textContent = label; const description = document.createElement("dd"); description.textContent = /资源|用量/.test(label) ? formatResource(value) : missing(value); const detail = rawValue(original ?? value); if (detail && detail !== description.textContent) description.title = detail; list.append(term, description); }
    host.append(list);
  }

  private arguments(): Record<string, unknown> {
    const result = JSON.parse(this.argumentsEditor.value);
    if (!result || Array.isArray(result) || typeof result !== "object") throw new Error("操作参数必须是 JSON 对象。");
    return result;
  }

  private async loadConfig(): Promise<void> {
    this.config.textContent = "正在读取现有项目配置…";
    try {
      const config = await this.api.get<Record<string, any>>("config");
      this.config.replaceChildren();
      const profile = document.createElement("pre"); profile.textContent = JSON.stringify({ profile: config.profile, engines: this.api.project.engines, capabilities: this.api.project.capabilities, blockers: config.blockers || this.api.project.blockers }, null, 2);
      const select = document.createElement("select"); select.setAttribute("aria-label", "现有项目范围");
      for (const lease of config.leases || []) {
        const option = document.createElement("option"); option.value = lease.lease_id;
        option.textContent = `${lease.lease_id} · ${lease.target ?? "Not provided"} · ${lease.remote_root ?? "Not provided"}`;
        select.append(option);
      }
      const resources = document.createElement("textarea"); resources.value = JSON.stringify(config.profile?.resources ?? {}, null, 2); resources.className = "wb-action-arguments";
      resources.setAttribute("aria-label", "项目资源配置 JSON");
      const result = document.createElement("pre"); result.setAttribute("aria-live", "polite");
      const run = async (action: string, payload: unknown) => {
        try { result.textContent = JSON.stringify(await this.api.request(this.api.url("config", action), "POST", payload), null, 2); }
        catch (error) { result.textContent = errorText(error); }
      };
      const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar";
      const choose = document.createElement("button"); choose.textContent = "使用所选范围与资源"; choose.disabled = !select.options.length;
      choose.onclick = () => { try { void run("select", { lease_id: select.value, resources: JSON.parse(resources.value) }); } catch (error) { result.textContent = errorText(error); } };
      const check = document.createElement("button"); check.textContent = "校验当前配置"; check.onclick = () => void run("check", {});
      const probe = document.createElement("button"); probe.textContent = "只读连接检查"; probe.onclick = () => void run("probe", {});
      const refresh = document.createElement("button"); refresh.textContent = "重新读取配置"; refresh.onclick = () => void this.loadConfig();
      toolbar.append(choose, check, probe, refresh);
      const create = document.createElement("details"); const summary = document.createElement("summary"); summary.textContent = "通过现有入口记录新项目范围";
      const schema = document.createElement("pre"); schema.textContent = JSON.stringify(config.lease_schema ?? {}, null, 2);
      const input = document.createElement("textarea"); input.className = "wb-action-arguments"; input.value = "{}"; input.setAttribute("aria-label", "新项目范围 JSON");
      const submit = document.createElement("button"); submit.textContent = "记录明确填写的新范围";
      submit.onclick = () => { try { void run("create", JSON.parse(input.value)); } catch (error) { result.textContent = errorText(error); } };
      create.append(summary, schema, input, submit);
      this.config.append(profile, select, resources, toolbar, create, result);
    } catch (error) { this.config.textContent = errorText(error); }
  }

  private async createTask(): Promise<void> {
    try {
      if (this.dirty()) throw new Error("存在未保存草稿。先保存输入，再检查并准备其精确版本。");
      const result = await this.api.request<{ operation_id: string }>(this.api.url("tasks"), "POST", {
        engine: this.engine.value, arguments: { input_path: this.input.value, ...this.arguments() }
      });
      this.followOperation(result.operation_id);
    } catch (error) { this.notify(errorText(error), true); }
  }

  private async act(task: Task, action: string): Promise<void> {
    try {
      if (["check", "prepare", "submit", "recover"].includes(action) && this.dirty()) throw new Error("存在未保存输入草稿。先保存或明确重新读取磁盘版本，再执行此动作。");
      if (action === "cancel" && !window.confirm(`取消本任务已登记的集群作业 ${task.job_id || task.scheduler?.job_id || "Not provided"}？`)) return;
      const actionArguments = this.arguments();
      if (action === "recover" && !Object.prototype.hasOwnProperty.call(actionArguments, "recovery_mode")) {
        const sources = ["本次原始输入", "已回收的最终结构"];
        const choice = await InputDialog.getItem({
          title: "从选定父计算创建新运行",
          label: `父计算：${task.calculation_id || task.run_id || task.current_run_id || this.id(task)}。新运行使用独立目录，父输入和产物保持原样。`,
          items: sources, current: 0, okLabel: "创建新运行", cancelLabel: "取消"
        });
        if (!choice.button.accept || !choice.value) return;
        actionArguments.recovery_mode = choice.value === sources[1] ? "final_geometry" : "original";
      }
      const result = await this.api.request<{ operation_id: string }>(this.api.url("tasks", `${this.id(task)}/${action}`), "POST", { arguments: actionArguments });
      this.followOperation(result.operation_id);
    } catch (error) { this.notify(errorText(error), true); }
  }

  private followOperation(id: string): void {
    if (this.operationTimer) clearTimeout(this.operationTimer);
    const sequence = ++this.operationSequence;
    this.operation.hidden = false; this.operation.textContent = `已接收操作 ${id}。关闭网页不会取消服务器操作。`;
    const poll = async () => {
      try {
        const result = await this.api.request<Record<string, unknown>>(`/api/operations/${encodeURIComponent(id)}`);
        if (sequence !== this.operationSequence) return;
        this.operation.textContent = JSON.stringify(result, null, 2);
        if (["completed", "failed", "uncertain", "cancelled"].includes(String(result.status))) { await this.refresh(); return; }
      } catch (error) { if (sequence !== this.operationSequence) return; this.operation.textContent = `操作观察已断开：${errorText(error)}。服务端执行情况需重新读取，不能据此重复提交。`; }
      this.operationTimer = setTimeout(() => void poll(), 1500);
    };
    void poll();
  }
}
