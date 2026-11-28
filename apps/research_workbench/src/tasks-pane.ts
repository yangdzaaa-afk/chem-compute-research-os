import { InputDialog } from "@jupyterlab/apputils";
import { WorkbenchApi, errorText } from "./api";
import { formatDiagnostic, formatDuration, formatLocalTime, formatMonitor, formatResource, formatSource, formatStatus, formatText, operationFeedback, rawValue, taskActionReason } from "./task-presentation";

type Task = Record<string, any>;
const actions = [
  ["check", "检查已保存输入"], ["prepare", "准备新运行"], ["submit", "提交"],
  ["status", "查询状态"], ["logs", "读取日志"], ["reconcile", "核对提交"],
  ["collect", "回收"], ["analyze", "分析"], ["recover", "恢复 / 下一轮"], ["cancel", "取消作业"]
] as const;
const missing = formatText;
interface OperationView { label: string; envelope: Record<string, any>; pending: boolean; timer?: ReturnType<typeof setTimeout> }

export class TasksPane {
  private tasks: Task[] = [];
  private selectedId: string | null = null;
  private loadSequence = 0;
  private readonly operations = new Map<string, OperationView>();
  private readonly logReads = new Map<string, OperationView>();
  private closed = false;
  private readonly list = document.createElement("nav");
  private readonly detail = document.createElement("div");
  private readonly operation = document.createElement("pre");
  private readonly operationPanel = document.createElement("section");
  private readonly operationSummary = document.createElement("p");
  private readonly operationDetails = document.createElement("details");
  private readonly argumentsEditor = document.createElement("textarea");
  private readonly engine = document.createElement("select");
  private readonly input = document.createElement("input");
  private readonly config = document.createElement("div");
  private readonly createButton = document.createElement("button");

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
    const newTask = this.createButton; newTask.textContent = "检查并准备任务";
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
    this.operationPanel.className = "wb-task-operation"; this.operationPanel.setAttribute("role", "status"); this.operationPanel.setAttribute("aria-live", "polite"); this.operationPanel.hidden = true;
    this.operationSummary.className = "wb-task-operation-summary";
    const operationDetailsTitle = document.createElement("summary"); operationDetailsTitle.textContent = "操作技术详情";
    this.operationDetails.append(operationDetailsTitle, this.operation); this.operationPanel.append(this.operationSummary, this.operationDetails);
    body.append(toolbar, create, argumentDetails, this.detail);
    host.append(this.list, body);
    window.addEventListener("pagehide", () => { this.closed = true; for (const operation of this.operations.values()) if (operation.timer) clearTimeout(operation.timer); }, { once: true });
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
      const schedulerState = task.scheduler?.state || task.scheduler_observation?.state || task.scheduler_state;
      const listedState = schedulerState && !["unknown", "not provided", "n/a", ""].includes(String(schedulerState).trim().toLowerCase()) ? schedulerState : task.status || task.phase;
      button.textContent = `${task.title || this.id(task)} · ${task.engine || "未提供"} · ${formatStatus(listedState)}`;
      button.title = rawValue(listedState) || "";
      button.setAttribute("aria-pressed", String(this.id(task) === this.selectedId));
      button.onclick = () => { this.selectedId = this.id(task); this.selectResult(this.selectedId); this.render(); };
      this.list.append(button);
    }
    this.detail.replaceChildren();
    const task = this.tasks.find(item => this.id(item) === this.selectedId);
    if (!task) { const note = document.createElement("p"); note.textContent = "选择一项任务查看输入版本、调度器证据、日志、回收和分析。"; this.detail.append(note, this.operationPanel); this.renderOperation(); return; }
    const heading = document.createElement("h2"); heading.textContent = task.title || this.id(task);
    const stages = document.createElement("div"); stages.className = "wb-task-stages";
    this.addFields(stages, [
      ["输入版本", task.input_revision], ["检查", task.check_stale ? "已过期 · 待检查" : formatStatus(task.check?.status || task.check_status), task.check?.status || task.check_status],
      ["运行阶段", formatStatus(task.phase || task.status), task.phase || task.status], ["解析状态", formatStatus(task.analysis?.status || task.parse_status), task.analysis?.status || task.parse_status],
      ["科学资格", formatStatus(task.scientific_qualification || task.qualification_ceiling || task.qualification), task.scientific_qualification || task.qualification_ceiling || task.qualification]
    ]);
    const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar";
    const unavailable = new Map<string, string[]>();
    const pending = this.operations.get(this.id(task));
    for (const [action, label] of actions) {
      const button = document.createElement("button"); button.textContent = label;
      const reason = pending?.pending ? `正在${pending.label}，完成后可继续操作。` : taskActionReason(task, action);
      button.disabled = !!reason; if (reason) button.title = reason;
      button.setAttribute("aria-busy", String(pending?.pending && pending.label === label));
      if (pending?.pending && pending.label === label) button.textContent = `${label}中…`;
      if (reason && !pending?.pending) unavailable.set(reason, [...(unavailable.get(reason) || []), label]);
      if (action === "cancel") button.className = "wb-danger";
      button.onclick = () => void this.act(task, action); toolbar.append(button);
    }
    const actionReasons = document.createElement("div"); actionReasons.className = "wb-task-action-reasons";
    for (const [reason, labels] of unavailable) { const note = document.createElement("p"); note.textContent = `${labels.join("、")}：${reason}`; actionReasons.append(note); }
    const observation = task.scheduler || task.scheduler_observation || task.observation || {};
    const scheduler = document.createElement("section"); const schedulerTitle = document.createElement("h3"); schedulerTitle.textContent = "真实调度器观察"; scheduler.append(schedulerTitle);
    const queryDiagnostics = observation.diagnostics || observation.query_errors || observation.source_errors || observation.errors || observation.error || task.diagnostics;
    const observationNotice = document.createElement("p"); observationNotice.className = "wb-scheduler-notice";
    if (observation.query_status === "failed") observationNotice.textContent = "本次 Slurm 查询失败，暂未取得有效状态。";
    else if (observation.query_status === "not_observed") observationNotice.textContent = "尚未查询该作业的调度器状态。点击“查询状态”读取。";
    else if (observation.query_status === "unverified" || observation.identity_verified === false) observationNotice.textContent = "已读到调度器记录，尚未核实是否属于本次计算；回收、取消等操作仍按原任务条件限制。";
    else if (["unknown", "not provided", ""].includes(String(observation.state || observation.scheduler_state || task.scheduler_state || "").toLowerCase()) && (observation.job_id || task.job_id)) observationNotice.textContent = "尚未取得该作业的有效调度器状态。";
    if (queryDiagnostics && formatDiagnostic(queryDiagnostics) !== "未提供") observationNotice.textContent += ` ${formatDiagnostic(queryDiagnostics)}`;
    if (observationNotice.textContent) scheduler.append(observationNotice);
    const schedulerFields: [string, unknown, unknown?][] = [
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
      ["查询 / 失败诊断", formatDiagnostic(task.failure || task.diagnostics || observation.error || queryDiagnostics), task.failure || task.diagnostics || observation.error || queryDiagnostics]
    ];
    const absentField = ([label, value]: [string, unknown, unknown?]) => {
      const displayed = /资源|用量/.test(label) ? formatResource(value) : missing(value);
      return /^未提供(?:\s*\/\s*未提供)*$/.test(displayed);
    };
    this.addFields(scheduler, schedulerFields.filter(field => !absentField(field)));
    const unavailableFields = schedulerFields.filter(absentField);
    if (unavailableFields.length) {
      const unavailableDetails = document.createElement("details"), unavailableSummary = document.createElement("summary");
      unavailableSummary.textContent = `本次尚无数据的字段（${unavailableFields.length} 项）`;
      const unavailableNote = document.createElement("p"); unavailableNote.textContent = "调度器或任务记录未返回这些值；它们没有被当作 0 或运行成功。";
      unavailableDetails.append(unavailableSummary, unavailableNote); this.addFields(unavailableDetails, unavailableFields); scheduler.append(unavailableDetails);
    }
    const logs = document.createElement("section"); const logsTitle = document.createElement("h3"); logsTitle.textContent = "日志与产物";
    const logRecord = task.logs && typeof task.logs === "object" ? task.logs : {};
    const logText = document.createElement("pre"); logText.textContent = missing(logRecord.text ?? logRecord.log_tail ?? (typeof task.logs === "string" ? task.logs : task.log_tail));
    const lastLogRead = this.logReads.get(this.id(task));
    if (logText.textContent === "未提供" && lastLogRead?.label === "读取日志" && !lastLogRead.pending) {
      const envelope = lastLogRead.envelope, outcome = envelope.result || {};
      if ([envelope.status, outcome.status].some(status => ["blocked", "failed", "error", "unknown"].includes(String(status)))) {
        logText.textContent = `本次日志读取失败：${formatDiagnostic([envelope.error, outcome.blockers, outcome.error, outcome.diagnostics])}`;
      }
    }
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
    const headline = document.createElement("p"); headline.className = "wb-task-headline";
    headline.textContent = `${formatStatus(observation.state || observation.scheduler_state || task.scheduler_state || task.phase || task.status)} · 作业 ${missing(observation.job_id || task.job_id)} · ${formatLocalTime(observation.observed_at || observation.updated_at)}${observation.query_status === "unverified" ? " · 记录身份待核对" : ""}`;
    const stageDetails = document.createElement("details"), stageSummary = document.createElement("summary"); stageSummary.textContent = "输入、运行阶段与科学资格"; stageDetails.append(stageSummary, stages, blockers);
    const provenance = document.createElement("details"), provenanceSummary = document.createElement("summary"); provenanceSummary.textContent = "计算标识与输入版本详情";
    const provenanceText = document.createElement("pre"); provenanceText.textContent = JSON.stringify({ calculation_id: task.calculation_id || task.run_id, input_revision: task.input_revision, input_files: task.input_files || task.input_hashes }, null, 2); provenance.append(provenanceSummary, provenanceText);
    this.detail.append(heading, headline, toolbar, this.operationPanel, actionReasons, scheduler, stageDetails, provenance, logs, history);
    this.renderOperation();
  }

  private renderOperation(): void {
    this.createButton.disabled = this.operations.get("__create__")?.pending === true;
    const state = this.operations.get(this.selectedId || "__create__");
    this.operationPanel.hidden = !state; this.operation.hidden = !state;
    if (!state) return;
    const feedback = operationFeedback(state.label, state.envelope);
    this.operationSummary.textContent = feedback.text;
    this.operationPanel.dataset.state = feedback.severity;
    this.operationPanel.setAttribute("aria-busy", String(state.pending));
    this.operation.textContent = JSON.stringify(state.envelope, null, 2);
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
    if (this.operations.get("__create__")?.pending) return;
    let operation: OperationView | undefined;
    try {
      if (this.dirty()) throw new Error("存在未保存草稿。先保存输入，再检查并准备其精确版本。");
      const arguments_ = { input_path: this.input.value, ...this.arguments() };
      this.selectedId = null; this.selectResult(null);
      operation = this.beginOperation("__create__", "检查并准备任务");
      const result = await this.api.request<{ operation_id: string }>(this.api.url("tasks"), "POST", {
        engine: this.engine.value, arguments: arguments_
      });
      this.followOperation(result.operation_id, "__create__", operation);
    } catch (error) { this.failOperation("__create__", operation, "检查并准备任务", error); }
  }

  private async act(task: Task, action: string): Promise<void> {
    const key = this.id(task), label = actions.find(item => item[0] === action)?.[1] || action;
    if (this.operations.get(key)?.pending) return;
    let operation: OperationView | undefined;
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
      operation = this.beginOperation(key, label);
      const result = await this.api.request<{ operation_id: string }>(this.api.url("tasks", `${this.id(task)}/${action}`), "POST", { arguments: actionArguments });
      this.followOperation(result.operation_id, key, operation);
    } catch (error) { this.failOperation(key, operation, label, error); }
  }

  private beginOperation(key: string, label: string): OperationView {
    const previous = this.operations.get(key);
    if (previous?.timer) clearTimeout(previous.timer);
    const state: OperationView = { label, envelope: { status: "accepted" }, pending: true };
    if (label === "读取日志") this.logReads.set(key, state);
    this.operations.set(key, state); this.render();
    return state;
  }

  private failOperation(key: string, state: OperationView | undefined, label: string, error: unknown): void {
    const failed = state || { label, envelope: {}, pending: false };
    failed.envelope = { status: "failed", error: { message: errorText(error) } }; failed.pending = false;
    if (label === "读取日志") this.logReads.set(key, failed);
    this.operations.set(key, failed); this.render(); this.notify(errorText(error), true);
  }

  private followOperation(id: string, key: string, state: OperationView): void {
    state.envelope = { operation_id: id, status: "accepted" }; this.renderOperation();
    const poll = async () => {
      if (this.closed || this.operations.get(key) !== state) return;
      try {
        const result = await this.api.request<Record<string, any>>(`/api/operations/${encodeURIComponent(id)}`);
        if (this.closed || this.operations.get(key) !== state) return;
        state.envelope = result; state.pending = operationFeedback(state.label, result).pending;
        this.renderOperation();
        if (!state.pending) { await this.refresh(); return; }
      } catch (error) {
        if (this.closed || this.operations.get(key) !== state) return;
        state.envelope = { operation_id: id, status: "running", observation_error: errorText(error) };
        this.renderOperation();
      }
      state.timer = setTimeout(() => void poll(), 1500);
    };
    void poll();
  }
}
