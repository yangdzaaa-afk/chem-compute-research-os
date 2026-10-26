const sampleProjection = {
  schema_version: "chem_compute.ops.research_workbench.v1",
  workspace_id: "workspace.tea-exploration",
  title: "茶展催化反应路径",
  updated_at: "刚刚收到局部结果",
  projection_state: "demo",
  stale: false,
  qualification_ceiling: "demo_only",
  blockers: [],
  warnings: ["当前显示的是内置演示数据，不是计算结果。"],
  next_actions: ["启动本地工作台服务并提供 projection.json 后再查看真实投影。"],
  evidence_refs: [],
  authoritative_refs: [],
  tasks: [
    { task_id: "task.path", title: "自由能路径筛选", status: "running", completed: 2, total: 8, needs_attention: false,
      stages: [{ stage_id: "stage.structure", label: "结构准备", status: "completed", completed: 8, total: 8 },
        { stage_id: "stage.optimize", label: "几何优化", status: "running", completed: 2, total: 8 },
        { stage_id: "stage.analysis", label: "结果整理", status: "pending", completed: 0, total: 1 }] },
    { task_id: "task.experiment", title: "实验与计算对照", status: "waiting", completed: 1, total: 3, needs_attention: true,
      stages: [{ stage_id: "stage.import", label: "表征数据整理", status: "waiting", completed: 1, total: 3 }] }
  ],
  structures: [{ structure_id: "structure.a", label: "A* · 起始态", format: "xyz", data: "3\nA*\nC 0 0 0\nO 1.25 0 0\nH 1.85 0.75 0" }],
  energy_path: [
    { point_id: "state.a", label: "A*", order: 0, energy: -10.2, relative_energy: 0, energy_kind: "free_energy", unit: "eV", status: "qualified", structure_ref: { ref_id: "structure.a", ref_type: "structure" }, calculation_ref: { ref_id: "calc.a", ref_type: "calculation" } },
    { point_id: "state.b", label: "B*", order: 1, energy: -9.8, relative_energy: 0.4, energy_kind: "free_energy", unit: "eV", status: "preliminary", calculation_ref: { ref_id: "calc.b", ref_type: "calculation" } },
    { point_id: "state.c", label: "C*", order: 2, energy: null, relative_energy: null, energy_kind: "free_energy", unit: "eV", status: "pending", calculation_ref: { ref_id: "calc.c", ref_type: "calculation" } }
  ],
  energy_series: [
    { series_id: "bare", label: "TiOₓ", color: "#2856a3", points: [
      { point_id: "bare.a", label: "A*", order: 0, relative_energy: 0, status: "qualified", structure_ref: { ref_id: "structure.a", ref_type: "structure" }, calculation_ref: { ref_id: "calc.a", ref_type: "calculation" } },
      { point_id: "bare.b", label: "B*", order: 1, relative_energy: -1.25, status: "preliminary" },
      { point_id: "bare.c", label: "C*", order: 2, relative_energy: null, status: "pending" },
    ] },
    { series_id: "decorated", label: "adFe–TiOₓ", color: "#ed4b9b", points: [
      { point_id: "decorated.a", label: "A*", order: 0, relative_energy: 0, status: "qualified" },
      { point_id: "decorated.b", label: "B*", order: 1, relative_energy: -1.55, status: "preliminary" },
      { point_id: "decorated.c", label: "C*", order: 2, relative_energy: null, status: "pending" },
    ] },
  ],
  figures: [
    { figure_id: "demo.adsorption", figure_type: "adsorption_energy", chart_type: "bar", title: "不同铜晶面的吸附能比较", x_axis_label: "铜晶面", y_axis_label: "吸附能", y_axis_unit: "eV", data_note: "演示数据，仅用于展示图形样式；不是论文数据或计算结果。", series: [
      { series_id: "furfural", label: "糠醛吸附", color: "#2856a3", points: [
        { point_id: "ads-211", x: "Cu(211)", y: -0.84, status: "illustrative" },
        { point_id: "ads-110", x: "Cu(110)", y: -0.62, status: "illustrative" },
        { point_id: "ads-100", x: "Cu(100)", y: -0.71, status: "illustrative" },
        { point_id: "ads-111", x: "Cu(111)", y: -0.53, status: "illustrative" },
      ] },
    ] },
    { figure_id: "demo.activation-barrier", figure_type: "activation_barrier", chart_type: "bar", title: "不同铜晶面上的反应能垒", x_axis_label: "基元反应", y_axis_label: "活化能垒", y_axis_unit: "eV", data_note: "演示数据，仅用于展示图形样式；不是论文数据或计算结果。", series: [
      { series_id: "cu211", label: "Cu(211)", color: "#2856a3", points: [
        { point_id: "barrier-211-a", x: "FCHO* → FCHOH*", y: 0.62, status: "illustrative" },
        { point_id: "barrier-211-b", x: "FCH₂O* → FCH₂OH*", y: 0.91, status: "illustrative" },
      ] },
      { series_id: "cu111", label: "Cu(111)", color: "#b24d36", points: [
        { point_id: "barrier-111-a", x: "FCHO* → FCHOH*", y: 0.78, status: "illustrative" },
        { point_id: "barrier-111-b", x: "FCH₂O* → FCH₂OH*", y: 1.14, status: "illustrative" },
      ] },
      { series_id: "cu100", label: "Cu(100)", color: "#43836b", points: [
        { point_id: "barrier-100-a", x: "FCHO* → FCHOH*", y: 0.55, status: "illustrative" },
        { point_id: "barrier-100-b", x: "FCH₂O* → FCH₂OH*", y: 0.83, status: "illustrative" },
      ] },
    ] },
    { figure_id: "demo.rdf", figure_type: "rdf", chart_type: "line", title: "径向分布函数", x_axis_label: "距离 r", x_axis_unit: "nm", y_axis_label: "径向分布函数 g(r)", data_note: "演示数据，仅用于展示图形样式；不是论文数据或轨迹分析结果。", series: [
      { series_id: "rdf-oo", label: "O–O", color: "#2856a3", points: [
        { point_id: "oo-0", x: 0.2, y: 0.0, status: "illustrative" }, { point_id: "oo-1", x: 0.3, y: 0.4, status: "illustrative" }, { point_id: "oo-2", x: 0.4, y: 3.8, status: "illustrative" }, { point_id: "oo-3", x: 0.5, y: 1.8, status: "illustrative" }, { point_id: "oo-4", x: 0.7, y: 1.0, status: "illustrative" }, { point_id: "oo-5", x: 1.0, y: 1.0, status: "illustrative" },
      ] },
      { series_id: "rdf-oh", label: "O–H", color: "#b24d36", points: [
        { point_id: "oh-0", x: 0.2, y: 0.0, status: "illustrative" }, { point_id: "oh-1", x: 0.3, y: 0.8, status: "illustrative" }, { point_id: "oh-2", x: 0.4, y: 2.7, status: "illustrative" }, { point_id: "oh-3", x: 0.5, y: 1.4, status: "illustrative" }, { point_id: "oh-4", x: 0.7, y: 1.0, status: "illustrative" }, { point_id: "oh-5", x: 1.0, y: 1.0, status: "illustrative" },
      ] },
      { series_id: "rdf-ok", label: "O–K", color: "#43836b", points: [
        { point_id: "ok-0", x: 0.2, y: 0.0, status: "illustrative" }, { point_id: "ok-1", x: 0.3, y: 0.2, status: "illustrative" }, { point_id: "ok-2", x: 0.4, y: 0.7, status: "illustrative" }, { point_id: "ok-3", x: 0.5, y: 1.5, status: "illustrative" }, { point_id: "ok-4", x: 0.7, y: 1.1, status: "illustrative" }, { point_id: "ok-5", x: 1.0, y: 1.0, status: "illustrative" },
      ] },
    ] },
    { figure_id: "demo.coordination-distance", figure_type: "coordination_number", chart_type: "line", title: "配位数随距离的累积变化", x_axis_label: "距离 r", x_axis_unit: "nm", y_axis_label: "配位数 N(r)", data_note: "演示数据，仅用于展示图形样式；配位数曲线应由相应 MD 分析结果提供。", series: [
      { series_id: "cn-low", label: "低盐", color: "#2856a3", points: [
        { point_id: "cnl-0", x: 0.2, y: 0.0, status: "illustrative" }, { point_id: "cnl-1", x: 0.35, y: 0.2, status: "illustrative" }, { point_id: "cnl-2", x: 0.5, y: 1.1, status: "illustrative" }, { point_id: "cnl-3", x: 0.65, y: 1.8, status: "illustrative" }, { point_id: "cnl-4", x: 0.8, y: 2.0, status: "illustrative" },
      ] },
      { series_id: "cn-high", label: "高盐", color: "#d28a36", points: [
        { point_id: "cnh-0", x: 0.2, y: 0.0, status: "illustrative" }, { point_id: "cnh-1", x: 0.35, y: 0.3, status: "illustrative" }, { point_id: "cnh-2", x: 0.5, y: 1.6, status: "illustrative" }, { point_id: "cnh-3", x: 0.65, y: 2.8, status: "illustrative" }, { point_id: "cnh-4", x: 0.8, y: 3.1, status: "illustrative" },
      ] },
    ] },
    { figure_id: "demo.coordination-concentration", figure_type: "concentration_trend", chart_type: "line", title: "配位数随电解质浓度的变化", x_axis_label: "K₂CO₃ 浓度", x_axis_unit: "mol L⁻¹", y_axis_label: "配位数（无量纲）", data_note: "演示数据，仅用于展示图形样式；不是论文数据或计算结果。", series: [
      { series_id: "cn-vs-c", label: "K⁺ 水合配位数", color: "#2856a3", points: [
        { point_id: "cnc-0", x: 0, y: 1.8, status: "illustrative" }, { point_id: "cnc-1", x: 1, y: 1.6, status: "illustrative" }, { point_id: "cnc-2", x: 2, y: 1.4, status: "illustrative" }, { point_id: "cnc-3", x: 3, y: 1.2, status: "illustrative" }, { point_id: "cnc-4", x: 4, y: 1.0, status: "illustrative" },
      ] },
    ] },
    { figure_id: "demo.hydrogen-bond-concentration", figure_type: "concentration_trend", chart_type: "line", title: "氢键数量随电解质浓度的变化", x_axis_label: "K₂CO₃ 浓度", x_axis_unit: "mol L⁻¹", y_axis_label: "氢键数量", y_axis_unit: "个", data_note: "演示数据，仅用于展示图形样式；不是论文数据或计算结果。", series: [
      { series_id: "hydrogen-bonds", label: "统计氢键", color: "#b24d36", points: [
        { point_id: "hbc-0", x: 0, y: 232, status: "illustrative" }, { point_id: "hbc-1", x: 1, y: 224, status: "illustrative" }, { point_id: "hbc-2", x: 2, y: 211, status: "illustrative" }, { point_id: "hbc-3", x: 3, y: 190, status: "illustrative" }, { point_id: "hbc-4", x: 4, y: 172, status: "illustrative" },
      ] },
    ] },
  ],
  raw_results: [
    { result_id: "result.a", label: "A* 总自由能", type: "free_energy", status: "qualified", value: "0.00 eV", source: "calc.a" },
    { result_id: "result.b", label: "B* 总自由能", type: "free_energy", status: "preliminary", value: "0.40 eV", source: "calc.b" }
  ]
};

sampleProjection.energy_path.forEach(point => { point.task_ids = ["task.path"]; });
sampleProjection.energy_series.forEach(series => { series.task_ids = ["task.path"]; });
sampleProjection.structures.forEach(structure => { structure.task_ids = ["task.path"]; });
sampleProjection.raw_results.forEach(result => { result.task_ids = ["task.path"]; });
sampleProjection.figures.forEach(figure => { figure.task_ids = ["task.experiment"]; });

const statusLabels = {
  ok: "已返回",
  completed: "已完成", failed: "失败", cancelled: "已取消", preliminary: "初步结果", pending: "等待计算",
  qualified: "已通过检查", running: "进行中", waiting: "等待输入", submitted: "已提交",
  collected: "已收回", planned: "已规划", blocked: "受阻", review: "需复核", unknown: "状态未知",
};
const state = {
  projection: sampleProjection,
  selectedTask: null,
  resultVersion: "current",
  selectedStructure: null,
  structureFollowLatest: true,
  expandedTasks: new Set(),
  view: sampleProjection,
  structureSignature: null,
  structureViewer: null,
  loadSequence: 0,
  dataSource: "示例数据（尚未连接投影）",
  serviceMode: false,
  projectId: null,
  projects: [],
  projectStream: null,
  catalogSequence: 0,
};

const emptyProjection = {
  schema_version: sampleProjection.schema_version,
  workspace_id: "workspace.unavailable",
  title: "科研工作区",
  updated_at: "等待投影",
  projection_state: "unavailable",
  stale: true,
  stale_reason: "投影文件不存在或无法通过 schema 校验。",
  qualification_ceiling: "not_qualified",
  blockers: ["workbench_projection_unavailable"],
  warnings: [],
  next_actions: ["检查 projection.json 路径和本地工作台服务。"],
  evidence_refs: [],
  authoritative_refs: [],
  tasks: [], structures: [], energy_path: [], energy_series: [], figures: [], raw_results: [],
};

function byId(id) { return document.getElementById(id); }
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>\"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
  }[character]));
}
function statusLabel(status) { return statusLabels[status] || status || "未标注"; }

function projectionStateLabel(stateValue, stale = false) {
  if (stale) return "投影已过期";
  return ({ live: "实时投影", stale: "投影已过期", demo: "演示数据", unavailable: "投影不可用", unspecified: "状态未声明" })[stateValue] || "状态未声明";
}

function renderProjectionNotices() {
  const projection = state.view;
  const notices = projection.stale_reason ? [`<span class="notice notice-warning">${escapeHtml(projection.stale_reason)}</span>`] : [];
  // Operation diagnostics live with their task; only legacy/global notices use this box.
  if (!(projection.notice_task_ids || []).length) {
    const messages = [...(projection.blockers || []), ...(projection.warnings || []), ...(projection.next_actions || [])];
    if (messages.length) notices.push(`<details class="notice"><summary>工作区提示（${messages.length}）</summary>${messages.map(item => `<p>${escapeHtml(item)}</p>`).join("")}</details>`);
  }
  byId("projection-notices").innerHTML = notices.join("");
  byId("projection-notices").hidden = !notices.length;
  byId("projection-state").textContent = projectionStateLabel(projection.projection_state, projection.stale);
  byId("qualification-ceiling").textContent = ({not_qualified: "尚待核查", engineering_validation: "已验证工具运行，科学条件仍需核查"})[projection.qualification_ceiling] || "按来源记录核查使用条件";
}

function renderResultNotes() {
  const host = byId("result-notes");
  const opened = new Set([...host.querySelectorAll("details[open]")].map(item => item.dataset.noteKey));
  const sameScope = host.dataset.scope === (state.selectedTask || "");
  host.dataset.scope = state.selectedTask || "";
  const tasks = state.projection.tasks.filter(task => !state.selectedTask || task.task_id === state.selectedTask);
  host.innerHTML = tasks.map(task => {
    const { note, bound, historical } = WorkbenchTaskScope.resultNote(task, state.resultVersion);
    const summary = historical ? (state.resultVersion === "history" ? `历史检查：${note.summary}` : "新一轮计算尚未分析；下方保留上次结果") : note?.summary || "尚无结果检查记录";
    const findings = note?.findings || ["操作状态只说明当前进度；结果到达并完成解析后显示检查证据。"];
    const described = new Set((note?.diagnostics || []).map(item => item.code));
    const diagnostics = [...new Set((task.stages || []).flatMap(stage => [...(stage.blockers || []), ...(stage.warnings || [])]))].filter(code => !described.has(code));
    const key = task.task_id;
    return `<article class="result-note" data-assessment="${escapeHtml(historical ? "historical" : note?.state || "missing")}">
      <div class="result-note-heading"><h2>${escapeHtml(task.title)}</h2><span class="badge">操作进度：${escapeHtml(statusLabel(task.status))}</span></div>
      <details class="note-body" data-note-key="${escapeHtml(key)}:body" ${(sameScope ? opened.has(`${key}:body`) : state.selectedTask) ? "open" : ""}>
      <summary class="result-note-summary">${escapeHtml(summary)}</summary>
      ${note && !bound ? `<p class="note-history">${historical ? "历史结果，仅对应下方标注的来源。" : "这条检查尚未绑定当前运行来源，请先核对。"}</p>` : ""}
      <ul class="note-findings">${findings.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
      ${note ? `<p class="note-next"><strong>${historical ? "上次结果的后续检查" : "后续检查"}：</strong>${note.next_actions.map(escapeHtml).join(" ")}</p><p class="note-limit">${escapeHtml(note.use_limit)}</p>` : ""}
      <details data-note-key="${escapeHtml(key)}" ${opened.has(key) ? "open" : ""}><summary>原始诊断与来源</summary>
        ${note ? `<p>结果来源：<code>${escapeHtml(note.source_id)}</code> · 记录时间：${escapeHtml(note.recorded_at)}</p>` : ""}
        ${note?.diagnostics?.map(item => `<p>${escapeHtml(item.message)} <code>${escapeHtml(item.code)}</code></p>`).join("") || ""}
        ${diagnostics.length ? `<p>其他阶段记录：${diagnostics.map(item => `<code>${escapeHtml(item)}</code>`).join(" · ")}</p>` : ""}
      </details>
      </details>
    </article>`;
  }).join("");
  host.hidden = !tasks.length;
}

function renderTasks() {
  const list = byId("task-list");
  if (!state.projection.tasks.length) {
    list.innerHTML = '<p class="empty-state">暂时没有任务</p>';
    return;
  }
  list.innerHTML = state.projection.tasks.map(task => `
    <button class="task-item ${task.task_id === state.selectedTask ? "active" : ""} ${state.expandedTasks.has(task.task_id) ? "expanded" : ""}" data-task="${escapeHtml(task.task_id)}" aria-expanded="${state.expandedTasks.has(task.task_id)}" type="button">
      <span class="task-line"><strong>${escapeHtml(task.title)}</strong><span>${escapeHtml(statusLabel(task.status))}${task.needs_attention ? " · 需关注" : ""}</span></span>
      <span class="stage-list">${task.stages.map(stage => {
        return `<span class="stage" data-status="${escapeHtml(stage.status)}"><span>${escapeHtml(stage.label)}</span><span class="stage-status">${escapeHtml(statusLabel(stage.status))}</span><span>${stage.completed}/${stage.total || "-"}</span></span>`;
      }).join("")}</span>
    </button>`).join("");
  list.querySelectorAll(".task-item").forEach(button => {
    button.addEventListener("click", () => {
      if (state.selectedTask !== button.dataset.task) {
        state.selectedStructure = null;
        state.structureFollowLatest = true;
      }
      state.selectedTask = button.dataset.task;
      state.expandedTasks.has(button.dataset.task)
        ? state.expandedTasks.delete(button.dataset.task)
        : state.expandedTasks.add(button.dataset.task);
      render();
    });
  });
}

function renderEnergyPath() {
  const series = Array.isArray(state.view.energy_series) && state.view.energy_series.length
    ? state.view.energy_series
    : [{ series_id: "default", label: "当前路径", color: "#2856a3", points: state.view.energy_path }];
  const allPoints = series.flatMap(item => item.points);
  const available = allPoints.filter(point => Number.isFinite(point.relative_energy));
  const orders = [...new Set(allPoints.map(point => point.order))].sort((a, b) => a - b);
  const labels = orders.map(order => allPoints.find(point => point.order === order)?.label || `状态 ${order + 1}`);
  byId("energy-total").textContent = `${available.length} / ${allPoints.length}`;
  byId("energy-badge").textContent = `${series.length} 条路径 · ${available.length} 个状态`;
  if (!allPoints.length) {
    if (window.Plotly?.purge) Plotly.purge(byId("energy-chart"));
    byId("energy-chart").innerHTML = '<p class="empty-state">当前范围还没有自由能数据。</p>';
    return;
  }
  byId("energy-chart").querySelector(".empty-state")?.remove();
  if (!window.Plotly) {
    renderFallbackEnergyChart(byId("energy-chart"), series);
    return;
  }
  const chart = byId("energy-chart");
  const traces = [];
  const annotations = [];
  const palette = ["#2856a3", "#ed4b9b", "#2a7f62", "#8b5a2b"];
  series.forEach((item, seriesIndex) => {
    const byOrder = new Map(item.points.map(point => [point.order, point]));
    const color = item.color || palette[seriesIndex % palette.length];
    const plateauX = [];
    const plateauY = [];
    const plateauRefs = [];
    const connectorX = [];
    const connectorY = [];
    const hitX = [];
    const hitY = [];
    const hitRefs = [];
    const hitText = [];
    orders.forEach((order, index) => {
      const point = byOrder.get(order);
      if (point?.relative_energy !== null && point?.relative_energy !== undefined) {
        plateauX.push(index - 0.28, index + 0.28, null);
        plateauY.push(point.relative_energy, point.relative_energy, null);
        plateauRefs.push(point.structure_ref?.ref_id || null, point.structure_ref?.ref_id || null, null);
        hitX.push(index);
        hitY.push(point.relative_energy);
        hitRefs.push(point.structure_ref?.ref_id || null);
        hitText.push(point.structure_ref ? "打开结构" : `${point.label} · ${point.relative_energy.toFixed(2)} eV`);
        annotations.push({ x: index, y: point.relative_energy, text: escapeHtml(point.label), showarrow: false, yshift: 15, font: { family: "Georgia, Times New Roman, serif", size: 15, color } });
      }
      const next = byOrder.get(orders[index + 1]);
      if (point?.relative_energy !== null && point?.relative_energy !== undefined && next?.relative_energy !== null && next?.relative_energy !== undefined) {
        connectorX.push(index + 0.28, index + 1 - 0.28, null);
        connectorY.push(point.relative_energy, next.relative_energy, null);
      }
    });
    traces.push({ x: plateauX, y: plateauY, customdata: plateauRefs, text: plateauRefs.map(ref => ref ? "打开结构" : ""), mode: "lines+markers", name: item.label, marker: { size: 4, color, opacity: 0.25 }, line: { color, width: 3 }, hoverinfo: "text" });
    traces.push({ x: connectorX, y: connectorY, mode: "lines", showlegend: false, line: { color, width: 2, dash: "dot" }, hoverinfo: "skip" });
    traces.push({ x: hitX, y: hitY, customdata: hitRefs, text: hitText, mode: "markers", showlegend: false, marker: { size: 18, color: "rgba(0,0,0,0)" }, hoverinfo: "text" });
  });
  Plotly.react(chart, traces, {
    uirevision: `${state.projection.workspace_id}:${state.selectedTask || "all"}:energy`,
    margin: { l: 72, r: 26, t: 34, b: 76 }, paper_bgcolor: "#ffffff", plot_bgcolor: "#ffffff",
    font: { family: "Georgia, Times New Roman, serif", color: "#111111", size: 14 }, annotations,
    xaxis: { title: { text: "Reaction coordinate", font: { family: "Georgia, Times New Roman, serif", size: 16 } }, tickvals: orders.map((_, index) => index), ticktext: labels, tickfont: { family: "Georgia, Times New Roman, serif", size: 13 }, showline: true, mirror: true, linewidth: 1.5, linecolor: "#111111", ticks: "outside", tickcolor: "#111111", showgrid: false, zeroline: false },
    yaxis: { title: { text: "Free energy (eV)", font: { family: "Georgia, Times New Roman, serif", size: 16 } }, tickfont: { family: "Georgia, Times New Roman, serif", size: 13 }, showline: true, mirror: true, linewidth: 1.5, linecolor: "#111111", ticks: "outside", tickcolor: "#111111", showgrid: false, zeroline: false },
    legend: { orientation: "h", x: 0, y: -0.24, font: { family: "Georgia, Times New Roman, serif", size: 13 }, bgcolor: "rgba(255,255,255,0)" }, hovermode: false,
  }, { responsive: true, displaylogo: false, toImageButtonOptions: { format: "svg", filename: "free-energy-profile" } });
  if (chart.removeAllListeners) chart.removeAllListeners("plotly_click");
  chart.on("plotly_click", event => {
    const structureId = event.points[0]?.customdata;
    if (structureId) selectStructure(structureId);
  });
}

const figureTypeLabels = {
  dos: "态密度 / 投影态密度",
  md_timeseries: "分子动力学时间序列",
  sampling_diagnostics: "采样统计诊断",
  energy_comparison: "能量对比",
  adsorption_energy: "吸附能",
  activation_barrier: "反应能垒",
  rdf: "径向分布函数",
  coordination_number: "配位数",
  concentration_trend: "浓度趋势",
  custom_xy: "计算结果",
};

function axisTitle(label, unit) {
  return unit ? `${label} (${unit})` : label;
}

function scientificSeriesStyle(figureType, series, index) {
  const colors = ["#2856a3", "#b24d36", "#43836b", "#8a6c9d", "#b07826", "#444444", "#8a4747", "#247e8e", "#6e7b32", "#9b6093", "#5c7190", "#9a6a45", "#40634b", "#66548c", "#984a75", "#548281"];
  const polarized = figureType === "dos" && /[↑↓]$/.test(series.label || "");
  const colorIndex = polarized ? Math.floor(index / 2) : index;
  return { color: series.color || colors[colorIndex % colors.length], dash: polarized && /↓$/.test(series.label) ? "dash" : "solid" };
}

function scientificPointError(point) {
  const valid = value => Number.isFinite(value) && value >= 0;
  if (valid(point.error_low) && valid(point.error_high)) return [point.error_low, point.error_high];
  return valid(point.error) ? [point.error, point.error] : null;
}

function scientificSeriesErrors(series) {
  const ranges = series.points.map(scientificPointError);
  if (!ranges.some(Boolean)) return null;
  return { type: "data", symmetric: false, array: ranges.map(range => range ? range[1] : null), arrayminus: ranges.map(range => range ? range[0] : null), visible: true, thickness: 1.2, width: 4 };
}

function renderFallbackSvg(host, { title, series, chartType, figureType, xAxisLabel, yAxisLabel, xAxisUnit, yAxisUnit }) {
  const width = 720;
  const legendExtra = Math.max(0, Math.ceil(series.length / 4) - 1) * 16;
  const height = 300 + legendExtra;
  const margin = { top: 18, right: 20, bottom: 58 + legendExtra, left: 68 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const points = series.flatMap(item => item.points || []).filter(point => Number.isFinite(point.y));
  if (!points.length) {
    host.innerHTML = '<p class="empty-state">暂时没有可绘制的数值，结果到达后会自动补入图中。</p>';
    return;
  }
  const allPoints = series.flatMap(item => item.points || []);
  const xs = allPoints.map(point => point.x).filter(value => value !== null && value !== "" && Number.isFinite(Number(value))).map(Number);
  const ys = points.flatMap(point => { const error = scientificPointError(point); return error ? [point.y - error[0], point.y + error[1]] : [Number(point.y)]; });
  const numericX = xs.length === allPoints.length;
  const categories = [...new Set(allPoints.map(point => String(point.x)))];
  const xMin = numericX ? xs.reduce((a, b) => Math.min(a, b), Infinity) : 0;
  const xMax = numericX ? Math.max(xs.reduce((a, b) => Math.max(a, b), -Infinity), xMin + 1) : Math.max(categories.length - 1, 1);
  let yMin = ys.reduce((a, b) => Math.min(a, b), figureType === "sampling_diagnostics" ? Infinity : 0);
  let yMax = ys.reduce((a, b) => Math.max(a, b), figureType === "sampling_diagnostics" ? -Infinity : yMin + 1);
  if (figureType === "sampling_diagnostics") {
    const pad = Math.max((yMax - yMin) * 0.08, Math.abs(yMin) * 1e-12, 1e-12);
    yMin -= pad; yMax += pad;
  }
  const xPosition = value => margin.left + ((numericX ? Number(value) : categories.indexOf(String(value))) - xMin) / (xMax - xMin) * plotWidth;
  const yPosition = value => margin.top + (yMax - Number(value)) / (yMax - yMin) * plotHeight;
  const ticks = [0, 0.5, 1].map(fraction => yMin + (yMax - yMin) * fraction);
  const grid = ticks.map(value => `<line x1="${figureType === "dos" ? margin.left - 4 : margin.left}" y1="${yPosition(value).toFixed(1)}" x2="${figureType === "dos" ? margin.left : width - margin.right}" y2="${yPosition(value).toFixed(1)}" stroke="#deded8" stroke-width="1"/><text x="${margin.left - 10}" y="${(yPosition(value) + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#5f5f59">${value.toFixed(2)}</text>`).join("");
  const traces = series.map((item, seriesIndex) => {
    const valid = (item.points || []).filter(point => Number.isFinite(point.y));
    const style = scientificSeriesStyle(figureType, item, seriesIndex);
    const color = style.color;
    if (chartType === "bar") {
      const barWidth = Math.max(10, Math.min(34, plotWidth / Math.max(valid.length * Math.max(series.length, 1) * 1.8, 1)));
      return valid.map(point => {
        const x = xPosition(point.x);
        const offset = (seriesIndex - (series.length - 1) / 2) * barWidth;
        const y = yPosition(Math.max(0, Number(point.y)));
        const base = yPosition(Math.min(0, Number(point.y)));
        return `<rect x="${(x + offset - barWidth / 2).toFixed(1)}" y="${Math.min(y, base).toFixed(1)}" width="${barWidth.toFixed(1)}" height="${Math.abs(base - y).toFixed(1)}" fill="${color}" opacity="0.88"><title>${escapeHtml(point.label || point.x)}: ${escapeHtml(point.y)}</title></rect>`;
      }).join("");
    }
    let connected = false;
    const path = chartType === "line" ? (item.points || []).map(point => {
      if (!Number.isFinite(point.y)) { connected = false; return ""; }
      const command = connected ? "L" : "M";
      connected = true;
      return `${command} ${xPosition(point.x).toFixed(1)} ${yPosition(point.y).toFixed(1)}`;
    }).join(" ") : "";
    const errorBars = valid.map(point => {
      const error = scientificPointError(point);
      if (!error) return "";
      const x = xPosition(point.x), low = yPosition(point.y - error[0]), high = yPosition(point.y + error[1]);
      return `<path data-error-bar="true" d="M ${x} ${low} L ${x} ${high} M ${x - 4} ${low} L ${x + 4} ${low} M ${x - 4} ${high} L ${x + 4} ${high}" stroke="${color}" stroke-width="1.2" fill="none"/>`;
    }).join("");
    const dots = figureType === "dos" ? "" : valid.map(point => `<circle cx="${xPosition(point.x).toFixed(1)}" cy="${yPosition(point.y).toFixed(1)}" r="3.2" fill="${color}"><title>${escapeHtml(point.label || point.x)}: ${escapeHtml(point.y)}</title></circle>`).join("");
    return `${path ? `<path d="${path}" fill="none" stroke="${color}" stroke-width="2"${style.dash === "dash" ? ' stroke-dasharray="5 3"' : ""}/>` : ""}${errorBars}${dots}`;
  }).join("");
  const tickValues = numericX ? [0, 0.25, 0.5, 0.75, 1].map(fraction => Number((xMin + (xMax - xMin) * fraction).toPrecision(5))) : [...new Set(allPoints.map(point => point.x))];
  const xLabels = tickValues.map(value => `<text x="${xPosition(value).toFixed(1)}" y="${height - margin.bottom + 22}" text-anchor="middle" font-size="10" fill="#5f5f59">${escapeHtml(numericX ? Number(Number(value).toPrecision(3)) : value)}</text>`).join("");
  const reference = figureType === "dos" && xMin <= 0 && xMax >= 0 ? `<line x1="${xPosition(0).toFixed(1)}" x2="${xPosition(0).toFixed(1)}" y1="${margin.top}" y2="${margin.top + plotHeight}" stroke="#666666" stroke-dasharray="4 4"/>` : "";
  const legend = series.map((item, index) => `<text x="${margin.left + (index % 4) * 155}" y="${height - 8 - legendExtra + Math.floor(index / 4) * 16}" font-size="10" fill="${scientificSeriesStyle(figureType, item, index).color}">${escapeHtml(item.label)}</text>`).join("");
  host.innerHTML = `<svg style="font-family: Georgia, Times New Roman, serif" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(title)}" xmlns="http://www.w3.org/2000/svg"><rect width="100%" height="100%" fill="#ffffff"/><text x="${margin.left}" y="14" font-size="11" fill="#5f5f59">${escapeHtml(title)}</text>${grid}${reference}<line x1="${margin.left}" y1="${margin.top + plotHeight}" x2="${width - margin.right}" y2="${margin.top + plotHeight}" stroke="#111111" stroke-width="1.2"/><line x1="${margin.left}" y1="${margin.top}" x2="${margin.left}" y2="${margin.top + plotHeight}" stroke="#111111" stroke-width="1.2"/>${traces}${xLabels}<text x="${width / 2}" y="${height - 30 - legendExtra}" text-anchor="middle" font-size="11" fill="#111111">${escapeHtml(axisTitle(xAxisLabel, xAxisUnit))}</text><text x="14" y="${height / 2}" text-anchor="middle" font-size="11" fill="#111111" transform="rotate(-90 14 ${height / 2})">${escapeHtml(axisTitle(yAxisLabel, yAxisUnit))}</text>${legend}</svg>`;
}

function renderFallbackEnergyChart(host, series) {
  const width = 760;
  const height = 395;
  const margin = { top: 22, right: 28, bottom: 76, left: 72 };
  const points = series.flatMap(item => item.points || []).filter(point => point.relative_energy !== null && point.relative_energy !== undefined);
  if (!points.length) {
    host.innerHTML = '<p class="empty-state">等待第一个能量状态到达。</p>';
    return;
  }
  const orders = [...new Set(series.flatMap(item => (item.points || []).map(point => point.order)))].sort((a, b) => a - b);
  const values = points.map(point => Number(point.relative_energy));
  const yMin = Math.min(0, ...values);
  const yMax = Math.max(...values, yMin + 1);
  const x = index => margin.left + (orders.length <= 1 ? 0 : index / (orders.length - 1)) * (width - margin.left - margin.right);
  const y = value => margin.top + (yMax - Number(value)) / (yMax - yMin) * (height - margin.top - margin.bottom);
  const palette = ["#2856a3", "#ed4b9b", "#2a7f62", "#8b5a2b"];
  const grid = [0, .5, 1].map(fraction => { const value = yMin + (yMax - yMin) * fraction; return `<line x1="${margin.left}" y1="${y(value).toFixed(1)}" x2="${width - margin.right}" y2="${y(value).toFixed(1)}" stroke="#deded8"/><text x="${margin.left - 10}" y="${(y(value) + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#5f5f59">${value.toFixed(2)}</text>`; }).join("");
  const traces = series.map((item, seriesIndex) => { const byOrder = new Map((item.points || []).map(point => [point.order, point])); const color = item.color || palette[seriesIndex % palette.length]; const parts = []; orders.forEach((order, index) => { const point = byOrder.get(order); const next = byOrder.get(orders[index + 1]); if (point?.relative_energy !== null && point?.relative_energy !== undefined) { parts.push(`<line x1="${(x(index) - 18).toFixed(1)}" y1="${y(point.relative_energy).toFixed(1)}" x2="${(x(index) + 18).toFixed(1)}" y2="${y(point.relative_energy).toFixed(1)}" stroke="${color}" stroke-width="3"/><circle cx="${x(index).toFixed(1)}" cy="${y(point.relative_energy).toFixed(1)}" r="4" fill="${color}"/><text x="${x(index).toFixed(1)}" y="${(y(point.relative_energy) - 12).toFixed(1)}" text-anchor="middle" font-size="11" fill="${color}">${escapeHtml(point.label || "")}</text>`); } if (point?.relative_energy !== null && point?.relative_energy !== undefined && next?.relative_energy !== null && next?.relative_energy !== undefined) parts.push(`<line x1="${(x(index) + 18).toFixed(1)}" y1="${y(point.relative_energy).toFixed(1)}" x2="${(x(index + 1) - 18).toFixed(1)}" y2="${y(next.relative_energy).toFixed(1)}" stroke="${color}" stroke-width="1.8" stroke-dasharray="3 3"/>`); }); return parts.join(""); }).join("");
  const labelsMarkup = orders.map((order, index) => `<text x="${x(index).toFixed(1)}" y="${height - margin.bottom + 24}" text-anchor="middle" font-size="11" fill="#5f5f59">${escapeHtml(series.flatMap(item => item.points || []).find(point => point.order === order)?.label || `状态 ${index + 1}`)}</text>`).join("");
  const legend = series.map((item, index) => `<text x="${margin.left + index * 130}" y="${height - 14}" font-size="11" fill="${item.color || palette[index % palette.length]}">${escapeHtml(item.label)}</text>`).join("");
  host.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="自由能台阶图" xmlns="http://www.w3.org/2000/svg"><rect width="100%" height="100%" fill="#ffffff"/>${grid}<line x1="${margin.left}" y1="${margin.top}" x2="${margin.left}" y2="${height - margin.bottom}" stroke="#111111"/><line x1="${margin.left}" y1="${height - margin.bottom}" x2="${width - margin.right}" y2="${height - margin.bottom}" stroke="#111111"/>${traces}${labelsMarkup}<text x="${width / 2}" y="${height - 38}" text-anchor="middle" font-size="12" fill="#111111">Reaction coordinate</text><text x="16" y="${height / 2}" text-anchor="middle" font-size="12" fill="#111111" transform="rotate(-90 16 ${height / 2})">Free energy (eV)</text>${legend}</svg>`;
}

function plotlyTraceId(seriesId) {
  // Plotly uses trace UIDs inside CSS selectors when cleaning an old plot.
  // Encode every code point so punctuation cannot break purge or collide with
  // another ID that already contains an escape-like substring.
  return "series-" + Array.from(String(seriesId), char => char.codePointAt(0).toString(16)).join("-");
}

function renderScientificFigures() {
  const figures = state.view.figures || [];
  const gallery = byId("figure-gallery");
  byId("figure-total").textContent = figures.length;
  if (!figures.length) {
    if (window.Plotly?.purge) gallery.querySelectorAll(".figure-chart").forEach(chart => Plotly.purge(chart));
    gallery.innerHTML = '<p class="empty-state">还没有其他计算图。结果数据到达后会按图形类型自动展示。</p>';
    return;
  }
  gallery.querySelector(".empty-state")?.remove();
  const wanted = new Set(figures.map(figure => figure.figure_id));
  const cards = new Map([...gallery.querySelectorAll("[data-figure]")].map(card => [card.dataset.figure, card]));
  for (const [id, card] of cards) {
    if (!wanted.has(id)) {
      if (window.Plotly?.purge) Plotly.purge(card.querySelector(".figure-chart"));
      card.remove();
    }
  }
  for (const figure of figures) {
    let card = cards.get(figure.figure_id);
    if (!card) {
      card = document.createElement("figure");
      card.className = "scientific-figure";
      card.dataset.figure = figure.figure_id;
      card.innerHTML = `<header class="scientific-figure-heading"><div><p class="figure-kicker"></p><h3></h3></div><span class="badge"></span></header><div class="figure-chart" role="img"></div><figcaption></figcaption>`;
      card.querySelector(".figure-chart").id = `figure-${figure.figure_id}`;
    }
    card.classList.toggle("scientific-figure-wide", figure.figure_type === "dos" && figure.series.length > 6);
    card.querySelector(".figure-kicker").textContent = figureTypeLabels[figure.figure_type] || "计算结果";
    card.querySelector("h3").textContent = figure.title;
    card.querySelector(".badge").textContent = `${figure.series.length} 组数据`;
    card.querySelector(".figure-chart").setAttribute("aria-label", figure.title);
    card.querySelector("figcaption").innerHTML = `${escapeHtml(figure.version_note || "")} · ${escapeHtml(figure.data_note || "")}${figure.source_ref ? ` · 图源 ${escapeHtml(figure.source_ref.ref_id)}` : ""}<span class="figure-point-source"></span>${outputSourcesHtml(figure)}`;
    gallery.appendChild(card);
  }

  if (!window.Plotly) {
    figures.forEach(figure => renderFallbackSvg(byId(`figure-${figure.figure_id}`), {
      title: figure.title,
      series: figure.series,
      chartType: figure.chart_type,
      figureType: figure.figure_type,
      xAxisLabel: figure.x_axis_label,
      xAxisUnit: figure.x_axis_unit,
      yAxisLabel: figure.y_axis_label,
      yAxisUnit: figure.y_axis_unit,
    }));
    return;
  }
  figures.forEach(figure => {
    const chart = byId(`figure-${figure.figure_id}`);
    const traces = figure.series.map((series, index) => {
      const style = scientificSeriesStyle(figure.figure_type, series, index);
      const color = style.color;
      const customdata = series.points.map(point => [point.status || "未标注", point.source_ref?.ref_id || ""]);
      const common = {
        uid: plotlyTraceId(series.series_id),
        x: series.points.map(point => point.x),
        y: series.points.map(point => point.y),
        customdata,
        ...(scientificSeriesErrors(series) ? { error_y: scientificSeriesErrors(series) } : {}),
        text: series.points.map(point => point.label || ""),
        name: series.label,
        marker: { color, size: 7, line: { color: "#ffffff", width: 0.8 } },
        hovertemplate: "%{text}<br>x: %{x}<br>y: %{y}<br>状态: %{customdata[0]}<br>来源: %{customdata[1]}<extra>%{fullData.name}</extra>",
      };
      if (figure.chart_type === "bar") return { ...common, type: "bar", marker: { ...common.marker, color } };
      return {
        ...common,
        type: "scatter",
        mode: figure.chart_type === "line" ? (figure.figure_type === "dos" ? "lines" : "lines+markers") : "markers",
        connectgaps: false,
        line: { color, width: 1.8, dash: style.dash },
      };
    });
    Plotly.react(chart, traces, {
      autosize: true,
      uirevision: `${state.projection.workspace_id}:${state.selectedTask || "all"}:${figure.figure_id}`,
      margin: { l: 62, r: 16, t: 12, b: 62 },
      paper_bgcolor: "#ffffff",
      plot_bgcolor: "#ffffff",
      font: { family: "Georgia, Times New Roman, serif", color: "#111111", size: 12 },
      barmode: figure.chart_type === "bar" ? "group" : undefined,
      shapes: figure.figure_type === "dos" ? [{ type: "line", x0: 0, x1: 0, yref: "paper", y0: 0, y1: 1, line: { color: "#666666", width: 1, dash: "dash" } }] : [],
      xaxis: {
        title: { text: axisTitle(figure.x_axis_label, figure.x_axis_unit), standoff: 10 },
        showline: true, mirror: true, linewidth: 1.2, linecolor: "#111111", ticks: "outside", tickcolor: "#111111",
        showgrid: false, zeroline: false, automargin: true,
      },
      yaxis: {
        title: { text: axisTitle(figure.y_axis_label, figure.y_axis_unit), standoff: 8 },
        showline: true, mirror: true, linewidth: 1.2, linecolor: "#111111", ticks: "outside", tickcolor: "#111111",
        showgrid: false, zeroline: false, automargin: true,
      },
      legend: { orientation: "h", x: 0, y: -0.32, font: { family: "Georgia, Times New Roman, serif", size: 11 }, bgcolor: "rgba(255,255,255,0)" },
      hoverlabel: { font: { family: "Arial, Helvetica, sans-serif", size: 11 } },
    }, {
      responsive: true,
      displaylogo: false,
      toImageButtonOptions: { format: "svg", filename: `chem-compute-${figure.figure_type}` },
    });
    if (chart.removeAllListeners) chart.removeAllListeners("plotly_click");
    chart.on("plotly_click", event => {
      const point = event.points[0];
      const sourceId = point?.customdata?.[1];
      const sourceElement = chart.closest(".scientific-figure")?.querySelector(".figure-point-source");
      if (sourceElement && sourceId) sourceElement.textContent = ` · 选中来源 ${sourceId}`;
    });
  });
}

function selectStructure(structureId, userSelected = true) {
  const structure = state.view.structures.find(item => item.structure_id === structureId);
  const viewerHost = byId("structure-viewer");
  if (!structure) {
    state.selectedStructure = null;
    state.structureSignature = null;
    state.structureViewer = null;
    byId("structure-label").textContent = "结构未到达";
    byId("structure-meta").textContent = "该结果已有能量，但结构文件尚未进入工作区。";
    viewerHost.replaceChildren();
    return;
  }
  state.selectedStructure = structureId;
  if (userSelected) state.structureFollowLatest = false;
  byId("structure-follow").checked = state.structureFollowLatest;
  byId("structure-choice").value = structureId;
  byId("structure-label").textContent = structure.label;
  const role = ({ initial: "初始模型，未经量化优化", observed: "输出中最后观察的结构，收敛状态需核查" })[structure.geometry_role] || "结构来源需核查";
  byId("structure-meta").textContent = `${structure.format.toUpperCase()} · ${WorkbenchTaskScope.versionLabel(structure.result_version)} · ${role} · ${structure.source_ref?.ref_id || "来源待核查"}`;
  const signature = JSON.stringify([structure.structure_id, structure.format, structure.data]);
  if (signature === state.structureSignature) return;
  state.structureSignature = signature;
  if (!window.$3Dmol) {
    state.structureSignature = null;
    viewerHost.textContent = "结构查看器未加载，原始结构数据仍保留在投影中。";
    return;
  }
  try {
    const freshViewer = !state.structureViewer;
    if (!state.structureViewer) {
      viewerHost.replaceChildren();
      state.structureViewer = $3Dmol.createViewer(viewerHost, { backgroundColor: "#ffffff" });
    }
    const viewer = state.structureViewer;
    viewer.clear();
    const model = viewer.addModel(structure.data, structure.format);
    if (!model.selectedAtoms({}).length) throw new Error("empty structure");
    viewer.setStyle({}, { stick: { radius: 0.14 }, sphere: { scale: 0.3 } });
    if (structure.format === "vasp") viewer.addUnitCell(model);
    viewer.zoomTo();
    if (freshViewer) {
      viewer.rotate(30, "y");
      viewer.rotate(20, "x");
    }
    viewer.render();
  } catch {
    state.structureSignature = null;
    state.structureViewer = null;
    viewerHost.textContent = "暂时无法显示此结构；可切换其他结构，原始数据仍保留在投影中。";
  }
}

function outputSourcesHtml(item) {
  const files = WorkbenchTaskScope.outputSources(item);
  if (!files.length) return '<small>输出文件来源待核查</small>';
  const inputs = WorkbenchTaskScope.outputSources({ output_identity: item.input_identity });
  const analysisInputs = WorkbenchTaskScope.outputSources({ output_identity: item.analysis_input_identity });
  const origin = item.output_origin === "collected" ? "本次收集文件" : "本地导入文件，作业归属待核查";
  const rows = entries => entries.map(file => `<div>${escapeHtml(file.name)} · ${file.bytes ?? "未知"} 字节<br>SHA-256: <code>${escapeHtml(file.sha256)}</code></div>`).join("");
  const key = JSON.stringify([item.analysis_id || "", files, inputs, analysisInputs]);
  const roleLabels = { source: "分析源文件（轨迹或能量）", tpr: "拓扑与运行参数（TPR）", index: "原子组索引" };
  const analysisRows = analysisInputs.map(file => ({ ...file, name: roleLabels[file.name] || file.name }));
  return `<details class="output-sources" data-output-source-key="${escapeHtml(key)}"><summary>${escapeHtml(origin)} · ${files.length} 个文件</summary>${rows(files)}<p>计算输入文件</p>${inputs.length ? rows(inputs) : "输入哈希未登记"}<p>本次分析输入</p>${analysisRows.length ? rows(analysisRows) : "分析输入哈希未登记"}<br><small>${analysisRows.length ? "分析前后内容与文件信息核对一致；此核对不提供不可变快照，也不证明轨迹属于某次作业。" : ""}文件身份一致不代表科学合格；输入哈希不证明参数实际生效</small></details>`;
}

function renderResults() {
  const results = WorkbenchTaskScope.resultRows(state.view);
  const structureByCalculation = new Map(state.view.energy_series?.flatMap(series => series.points) .filter(point => point.calculation_ref && point.structure_ref).map(point => [point.calculation_ref.ref_id, point.structure_ref.ref_id]) || []);
  byId("result-table").innerHTML = results.length
    ? results.map(result => `<tr class="result-row" data-structure="${escapeHtml(result.structure_ref?.ref_id || structureByCalculation.get(result.source) || "")}"><td>${escapeHtml(result.label)}</td><td>${escapeHtml(({ operation_status: "操作记录", scheduler_job_status: "作业状态", energy_ev: "计算能量", last_scf_energy_hartree: "SCF 总能量", max_force_ev_per_ang: "最大受力", gaussian_geometry_maximum_force: "最大力判据", gaussian_geometry_rms_force: "均方根力判据", gaussian_geometry_maximum_displacement: "最大位移判据", gaussian_geometry_rms_displacement: "均方根位移判据", diffusion_coefficient: "扩散系数" })[result.type] || result.type)}</td><td class="state-${escapeHtml(result.status)}">${escapeHtml(result.type === "operation_status" ? "已记录" : statusLabel(result.status))}</td><td>${escapeHtml(result.value ?? "等待")}</td><td>${escapeHtml(result.source)}${["operation_status", "scheduler_job_status"].includes(result.type) ? "" : `<br><small>${escapeHtml(WorkbenchTaskScope.versionLabel(result.result_version))}</small>${outputSourcesHtml(result)}`}</td></tr>`).join("")
    : '<tr><td colspan="5" class="empty-state">暂时没有结果，后续结果到达后会增量显示。</td></tr>';
  byId("result-table").querySelectorAll("tr[data-structure]").forEach(row => row.addEventListener("click", () => row.dataset.structure && selectStructure(row.dataset.structure)));
}

function render() {
  const openedSources = new Set([...document.querySelectorAll("details.output-sources[open]")].map(item => item.dataset.outputSourceKey));
  const projection = state.projection;
  byId("save-report").href = projectEndpoint("report.html");
  byId("save-report").hidden = Boolean(state.reportMode || !state.serviceMode || ["demo", "unavailable"].includes(projection.projection_state));
  state.view = WorkbenchTaskScope.selectResultVersion(WorkbenchTaskScope.selectProjection(projection, state.selectedTask), state.resultVersion);
  byId("energy-version-note").textContent = `${state.resultVersion === "history" ? "历史结果；按计算来源分别绘制。" : "当前与来源待核查；两类数据分别绘制。"} `;
  const task = projection.tasks.find(item => item.task_id === state.selectedTask);
  byId("view-scope").textContent = task ? task.title : "全部任务";
  byId("all-tasks").setAttribute("aria-pressed", String(!state.selectedTask));
  const unassigned = WorkbenchTaskScope.unassignedCount(projection);
  byId("scope-note").textContent = unassigned ? `有 ${unassigned} 项数据尚未归属任务，仅在“全部任务”中显示。` : "图、结果和结构随任务一起切换。";
  byId("workspace-title").textContent = projection.title;
  byId("updated-at").textContent = projection.updated_at || "已更新";
  byId("data-source").textContent = state.dataSource;
  byId("projection-state").textContent = projectionStateLabel(projection.projection_state, projection.stale);
  byId("active-count").textContent = projection.tasks.filter(task => task.status === "running").length;
  byId("attention-count").textContent = projection.tasks.filter(task => task.needs_attention).length;
  byId("task-total").textContent = projection.tasks.length;
  byId("result-total").textContent = WorkbenchTaskScope.resultRows(state.view).length;
  renderProjectionNotices();
  if (state.reportMode) byId("projection-state").textContent = "固定阶段报告";
  renderTasks();
  renderResultNotes();
  const hasEnergy = state.view.energy_path.length || state.view.energy_series.some(series => series.points.length);
  byId("energy-panel").hidden = !hasEnergy;
  byId("structure-panel").hidden = !state.view.structures.length;
  document.querySelector(".workspace-grid").hidden = !hasEnergy && !state.view.structures.length;
  renderEnergyPath();
  renderScientificFigures();
  renderResults();
  document.querySelectorAll("details.output-sources").forEach(item => { item.open = openedSources.has(item.dataset.outputSourceKey); });
  state.selectedStructure = WorkbenchTaskScope.structureSelection(state.view.structures, state.selectedStructure, state.structureFollowLatest);
  byId("structure-choice").innerHTML = WorkbenchTaskScope.structureChoices(state.view.structures).map(item => `<option value="${escapeHtml(item.structure_id)}">${escapeHtml(item.choice_label)}</option>`).join("");
  byId("structure-follow").checked = state.structureFollowLatest;
  if (state.selectedStructure) selectStructure(state.selectedStructure, false);
  else {
    byId("structure-label").textContent = "尚无结构";
    byId("structure-meta").textContent = "当前任务范围还没有可查看的结构。";
    byId("structure-viewer").replaceChildren();
    state.structureViewer = null;
    state.structureSignature = null;
  }
}

byId("structure-choice").addEventListener("change", event => selectStructure(event.target.value));
byId("structure-follow").addEventListener("change", event => { state.structureFollowLatest = event.target.checked; render(); });

byId("all-tasks").addEventListener("click", () => { state.selectedTask = null; state.selectedStructure = null; state.structureFollowLatest = true; render(); });

byId("show-results").addEventListener("click", () => byId("result-table").closest(".results-panel").scrollIntoView({ behavior: "smooth" }));
byId("result-version").addEventListener("change", event => { state.resultVersion = event.target.value; state.selectedStructure = null; state.structureFollowLatest = true; render(); });

function projectEndpoint(path, projectId = state.projectId) {
  return `./${path}${projectId == null ? "" : `?project=${encodeURIComponent(projectId)}`}`;
}

function renderProjects() {
  byId("project-navigation").hidden = state.reportMode || !state.projects.length;
  byId("project-list").innerHTML = state.projects.map((project, index) => `<button type="button" class="project-choice" data-project="${escapeHtml(project.project_id)}" aria-pressed="${project.project_id === state.projectId}"><strong>${escapeHtml(project.title)}${state.projects.filter(other => other.title === project.title).length > 1 ? ` · 项目 ${index + 1}` : ""}</strong><small>${project.status === "unavailable" ? "暂时无法读取" : `${project.running_tasks ?? 0} 项进行中 · ${project.attention_tasks ?? 0} 项需关注${project.stale ? " · 数据已过期" : ""}`}</small></button>`).join("");
  byId("project-list").querySelectorAll("button[data-project]").forEach(button => button.addEventListener("click", () => switchProject(button.dataset.project)));
}

async function loadProjectCatalog() {
  const sequence = ++state.catalogSequence;
  try {
    const response = await fetch("./projects", { cache: "no-store" });
    if (!response.ok) throw new Error("project catalog unavailable");
    const catalog = await response.json();
    if (catalog?.schema_version !== "chem_compute.ops.workbench_projects.v1" || !Array.isArray(catalog.projects)) throw new Error("invalid project catalog");
    if (sequence !== state.catalogSequence) return null;
    state.projects = catalog.projects.slice(0, 32).filter(project => /^project\.[a-f0-9]{24}$/.test(project.project_id) && typeof project.title === "string");
    byId("project-catalog-note").textContent = "";
    renderProjects();
    return catalog;
  } catch (_error) {
    if (sequence === state.catalogSequence && state.projects.length) byId("project-catalog-note").textContent = "项目摘要暂时无法更新；当前项目数据单独读取。";
    return null;
  }
}

async function switchProject(projectId, { updateUrl = true } = {}) {
  const generation = state.projectGeneration = (state.projectGeneration || 0) + 1;
  ++state.loadSequence;
  state.projectStream?.close();
  state.projectStream = null;
  state.projectId = projectId;
  state.projection = { ...emptyProjection, title: state.projects.find(project => project.project_id === projectId)?.title || "科研工作区" };
  state.selectedTask = null;
  state.selectedStructure = null;
  state.structureFollowLatest = true;
  state.structureSignature = null;
  state.expandedTasks = new Set();
  state.resultVersion = "current";
  byId("result-version").value = "current";
  state.dataSource = "正在读取所选项目";
  if (updateUrl) {
    const url = new URL(window.location.href);
    if (projectId == null) url.searchParams.delete("project");
    else url.searchParams.set("project", projectId);
    window.history.replaceState(null, "", url);
  }
  renderProjects();
  render();
  await loadProjection({ serviceMode: true, projectId });
  if (state.projectId !== projectId || state.projectGeneration !== generation) return;
  const events = new EventSource(projectEndpoint("events", projectId));
  state.projectStream = events;
  const current = () => state.projectStream === events && state.projectId === projectId && state.projectGeneration === generation;
  events.addEventListener("projection.updated", () => { if (current()) loadProjection({ serviceMode: true, projectId }); });
  events.addEventListener("projects.updated", () => { if (current()) loadProjectCatalog(); });
  events.onerror = () => {
    if (!current()) return;
    loadProjection({ serviceMode: true, projectId });
    loadProjectCatalog();
  };
}

async function loadProjection({ serviceMode = state.serviceMode, projectId = state.projectId } = {}) {
  const sequence = ++state.loadSequence;
  try {
    const response = await fetch(projectEndpoint("projection.json", projectId), { cache: "no-store" });
    if (!response.ok) throw new Error(`projection.json: ${response.status}`);
    const projection = await response.json();
    if (projection?.schema_version !== sampleProjection.schema_version) throw new Error("unsupported projection schema");
    if (sequence !== state.loadSequence || projectId !== state.projectId) return;
    Object.assign(state, WorkbenchTaskScope.reconcileSelection(state, projection));
    state.projection = projection;
    state.dataSource = serviceMode ? "本地只读工作台服务" : "同目录 projection.json";
    state.serviceMode = serviceMode;
  } catch (error) {
    if (sequence !== state.loadSequence || projectId !== state.projectId) return;
    if (serviceMode) {
      state.projection = WorkbenchTaskScope.unavailableProjection(state.projection, emptyProjection);
      state.dataSource = "暂时无法读取最新投影，等待重新连接";
      state.serviceMode = true;
    } else {
      console.info("Using embedded workbench fixture", error.message);
    }
  }
  render();
}

async function connectWorkbench() {
  const reportElement = byId("workbench-report-data");
  if (reportElement) {
    // A snapshot must never probe a service or fall back to illustrative data.
    state.reportMode = true;
    state.projection = emptyProjection;
    try {
      const report = JSON.parse(reportElement.textContent);
      if (report?.manifest?.schema_version !== "chem_compute.ops.workbench_report.v1" || report?.projection?.schema_version !== sampleProjection.schema_version) throw new Error("unsupported report schema");
      if (!["tasks", "figures", "structures", "energy_path", "energy_series", "raw_results"].every(key => Array.isArray(report.projection[key])) || typeof report.projection.workspace_id !== "string" || typeof report.projection.title !== "string") throw new Error("incomplete report projection");
      state.projection = report.projection;
      state.dataSource = "内嵌结果快照 · 不接收后续更新";
    } catch (error) {
      state.dataSource = "报告数据损坏，无法展示";
      console.error("Invalid report snapshot", error.message);
    }
    render();
    return;
  }
  try {
    const health = await fetch("./health", { cache: "no-store" });
    if (health.ok) {
      state.serviceMode = true;
      const catalog = await loadProjectCatalog();
      const requested = new URLSearchParams(window.location.search).get("project");
      await switchProject(requested ?? catalog?.default_project ?? null, { updateUrl: false });
      return;
    }
  } catch (error) {
    console.info("Workbench service unavailable", error.message);
  }
  await loadProjection({ serviceMode: false });
}

connectWorkbench();
