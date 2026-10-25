const sampleProjection = {
  schema_version: "chem_compute.ops.research_workbench.v1",
  workspace_id: "workspace.tea-exploration",
  title: "茶展催化反应路径",
  updated_at: "刚刚收到局部结果",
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
  raw_results: [
    { result_id: "result.a", label: "A* 总自由能", type: "free_energy", status: "qualified", value: "0.00 eV", source: "calc.a" },
    { result_id: "result.b", label: "B* 总自由能", type: "free_energy", status: "preliminary", value: "0.40 eV", source: "calc.b" }
  ]
};

const statusLabels = {
  completed: "已完成", failed: "失败", preliminary: "初步结果", pending: "等待计算",
  qualified: "已通过检查", running: "进行中", waiting: "等待输入",
};
const state = {
  projection: sampleProjection,
  selectedTask: sampleProjection.tasks[0].task_id,
  selectedStructure: null,
  expandedTasks: new Set([sampleProjection.tasks[0].task_id]),
  dataSource: "示例数据（尚未连接投影）",
};

function byId(id) { return document.getElementById(id); }
function percent(done, total) { return total ? Math.min(100, Math.round((done / total) * 100)) : 0; }
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>\"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
  }[character]));
}
function statusLabel(status) { return statusLabels[status] || status || "未标注"; }

function renderTasks() {
  const list = byId("task-list");
  if (!state.projection.tasks.length) {
    list.innerHTML = '<p class="empty-state">暂时没有任务</p>';
    return;
  }
  list.innerHTML = state.projection.tasks.map(task => `
    <button class="task-item ${task.task_id === state.selectedTask ? "active" : ""} ${state.expandedTasks.has(task.task_id) ? "expanded" : ""}" data-task="${escapeHtml(task.task_id)}" aria-expanded="${state.expandedTasks.has(task.task_id)}" type="button">
      <span class="task-line"><strong>${escapeHtml(task.title)}</strong><span>${task.completed}/${task.total}</span></span>
      <span class="task-progress"><i style="width:${percent(task.completed, task.total)}%"></i></span>
      <span class="stage-list">${task.stages.map(stage => `<span class="stage"><span>${escapeHtml(stage.label)}</span><span>${stage.completed}/${stage.total || "-"}</span></span>`).join("")}</span>
    </button>`).join("");
  list.querySelectorAll(".task-item").forEach(button => {
    button.addEventListener("click", () => {
      state.selectedTask = button.dataset.task;
      state.expandedTasks.has(button.dataset.task)
        ? state.expandedTasks.delete(button.dataset.task)
        : state.expandedTasks.add(button.dataset.task);
      renderTasks();
    });
  });
}

function renderEnergyPath() {
  const series = Array.isArray(state.projection.energy_series) && state.projection.energy_series.length
    ? state.projection.energy_series
    : [{ series_id: "default", label: "当前路径", color: "#2856a3", points: state.projection.energy_path }];
  const allPoints = series.flatMap(item => item.points);
  const available = allPoints.filter(point => point.relative_energy !== null);
  const orders = [...new Set(allPoints.map(point => point.order))].sort((a, b) => a - b);
  const labels = orders.map(order => allPoints.find(point => point.order === order)?.label || `状态 ${order + 1}`);
  byId("energy-total").textContent = `${available.length} / ${allPoints.length}`;
  byId("energy-badge").textContent = `${series.length} 条路径 · ${available.length} 个状态`;
  if (!window.Plotly) {
    byId("energy-chart").innerHTML = '<p class="empty-state">图表库未加载，能量数据仍可在下方结果表查看。</p>';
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

function selectStructure(structureId) {
  const structure = state.projection.structures.find(item => item.structure_id === structureId);
  const viewerHost = byId("structure-viewer");
  if (!structure) {
    byId("structure-label").textContent = "结构未到达";
    byId("structure-meta").textContent = "该结果已有能量，但结构文件尚未进入工作区。";
    viewerHost.replaceChildren();
    return;
  }
  state.selectedStructure = structureId;
  byId("structure-label").textContent = structure.label;
  byId("structure-meta").textContent = `${structure.format.toUpperCase()} · ${structure.structure_id} · 点击结果可回溯来源`;
  viewerHost.replaceChildren();
  if (!window.$3Dmol) {
    viewerHost.textContent = "结构查看器未加载，原始结构数据仍保留在投影中。";
    return;
  }
  const viewer = $3Dmol.createViewer(viewerHost, { backgroundColor: "#ffffff" });
  viewer.addModel(structure.data, structure.format);
  viewer.setStyle({}, { stick: { radius: 0.14 }, sphere: { scale: 0.3 } });
  viewer.zoomTo();
  viewer.render();
}

function renderResults() {
  const results = state.projection.raw_results;
  const structureByCalculation = new Map(state.projection.energy_series?.flatMap(series => series.points) .filter(point => point.calculation_ref && point.structure_ref).map(point => [point.calculation_ref.ref_id, point.structure_ref.ref_id]) || []);
  byId("result-table").innerHTML = results.length
    ? results.map(result => `<tr class="result-row" data-structure="${escapeHtml(structureByCalculation.get(result.source) || "")}"><td>${escapeHtml(result.label)}</td><td>${escapeHtml(result.type)}</td><td class="state-${escapeHtml(result.status)}">${escapeHtml(statusLabel(result.status))}</td><td>${escapeHtml(result.value ?? "等待")}</td><td>${escapeHtml(result.source)}</td></tr>`).join("")
    : '<tr><td colspan="5" class="empty-state">暂时没有结果，后续结果到达后会增量显示。</td></tr>';
  byId("result-table").querySelectorAll("tr[data-structure]").forEach(row => row.addEventListener("click", () => selectStructure(row.dataset.structure)));
}

function render() {
  const projection = state.projection;
  byId("workspace-title").textContent = projection.title;
  byId("updated-at").textContent = projection.updated_at || "已更新";
  byId("data-source").textContent = state.dataSource;
  byId("active-count").textContent = projection.tasks.filter(task => task.status === "running").length;
  byId("attention-count").textContent = projection.tasks.filter(task => task.needs_attention).length;
  byId("task-total").textContent = projection.tasks.length;
  byId("result-total").textContent = projection.raw_results.length;
  renderTasks();
  renderEnergyPath();
  renderResults();
  if (state.selectedStructure) selectStructure(state.selectedStructure);
}

byId("show-results").addEventListener("click", () => byId("result-table").closest(".results-panel").scrollIntoView({ behavior: "smooth" }));

async function loadProjection() {
  try {
    const response = await fetch("./projection.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`projection.json: ${response.status}`);
    const projection = await response.json();
    if (projection?.schema_version !== sampleProjection.schema_version) throw new Error("unsupported projection schema");
    state.projection = projection;
    state.selectedTask = projection.tasks[0]?.task_id || null;
    state.expandedTasks = new Set(state.selectedTask ? [state.selectedTask] : []);
    state.dataSource = "同目录 projection.json";
  } catch (error) {
    console.info("Using embedded workbench fixture", error.message);
  }
  render();
}

loadProjection();
