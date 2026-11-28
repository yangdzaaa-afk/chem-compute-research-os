const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const scope = require("../task_scope.js");
const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const code = source.slice(source.indexOf("function projectEndpoint("), source.indexOf("async function connectWorkbench()"));

function harness() {
  const requests = [], streams = [], rendered = [];
  const state = { projectId: null, projects: [], projection: {}, loadSequence: 0, catalogSequence: 0 };
  const empty = { workspace_id: "empty", projection_state: "unavailable", tasks: [] };
  const elements = new Map();
  class Events {
    constructor(url) { this.url = url; this.listeners = {}; streams.push(this); }
    close() { this.closed = true; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
  }
  const context = vm.createContext({
    state, emptyProjection: empty, PROJECTION_SCHEMA_VERSION: "test",
    WorkbenchTaskScope: scope, EventSource: Events, URL,
    window: { location: { href: "http://localhost/" }, history: { replaceState() {} } },
    escapeHtml: text => String(text),
    byId(id) { if (!elements.has(id)) elements.set(id, { querySelectorAll: () => [] }); return elements.get(id); },
    render: () => rendered.push(state.projection),
    console,
    fetch(url) {
      return new Promise(resolve => requests.push({ url, finish(payload, ok = true) { resolve({ ok, status: ok ? 200 : 404, json: async () => payload }); } }));
    },
  });
  vm.runInContext(code, context);
  const payload = title => ({ schema_version: "test", workspace_id: "same-on-purpose", title, projection_state: "live", tasks: [{ task_id: "same-task" }] });
  return { context, state, requests, streams, rendered, payload };
}

test("late first-project response cannot replace second-project data or attach its stream", async () => {
  const h = harness();
  const first = h.context.switchProject("first");
  const second = h.context.switchProject("second");
  h.requests[1].finish(h.payload("B"));
  await second;
  h.requests[0].finish(h.payload("A"));
  await first;
  assert.equal(h.state.projection.title, "B");
  assert.equal(h.streams.length, 1);
  assert.equal(h.streams[0].url, "./events?project=second");
  assert.equal(h.rendered.some(item => item.title === "A"), false);
});

test("initial workbench source has no embedded scientific projection", () => {
  assert.doesNotMatch(source, /const sampleProjection\s*=/);
  assert.match(source, /projection:\s*emptyProjection/);
  assert.match(source, /view:\s*emptyProjection/);
  assert.doesNotMatch(source, /示例数据（尚未连接投影）/);
});

test("offline projection failure starts unavailable instead of preserving an empty placeholder", async () => {
  const h = harness();
  const loading = h.context.loadProjection({ serviceMode: false, projectId: null });
  h.requests[0].finish({}, false);
  await loading;
  assert.equal(h.state.projection.projection_state, "unavailable");
  assert.equal(h.state.projection.tasks.length, 0);
  assert.match(h.state.dataSource, /无法读取真实投影|等待真实投影/);
});

test("offline projection failure preserves a real snapshot and marks it stale", async () => {
  const h = harness();
  h.state.projection = h.payload("real snapshot");
  const loading = h.context.loadProjection({ serviceMode: false, projectId: null });
  h.requests[0].finish({}, false);
  await loading;
  assert.equal(h.state.projection.title, "real snapshot");
  assert.equal(h.state.projection.stale, true);
  assert.match(h.state.projection.stale_reason, /保留上次结果/);
  assert.match(h.state.dataSource, /无法读取真实投影/);
});

test("switch clears prior data; unreadable second project cannot retain first even with identical workspace IDs", async () => {
  const h = harness();
  const a = h.context.switchProject("first");
  h.requests[0].finish(h.payload("A"));
  await a;
  h.state.selectedTask = "same-task";
  const old = h.streams[0];
  const b = h.context.switchProject("second");
  assert.equal(old.closed, true);
  assert.equal(h.state.projection.projection_state, "unavailable");
  assert.equal(h.state.selectedTask, null);
  old.listeners["projection.updated"]();
  old.onerror();
  assert.equal(h.requests.length, 2);
  h.requests[1].finish({}, false);
  await b;
  assert.equal(h.state.projection.projection_state, "unavailable");
  assert.notEqual(h.state.projection.title, "A");
  assert.equal(h.context.projectEndpoint("report.html"), "./report.html?project=second");
});

test("A to B to A rapid navigation binds exactly the newest stream", async () => {
  const h = harness();
  const a1 = h.context.switchProject("A");
  const b = h.context.switchProject("B");
  const a2 = h.context.switchProject("A");
  h.requests[2].finish(h.payload("new A"));
  await a2;
  h.requests[0].finish(h.payload("old A"));
  h.requests[1].finish(h.payload("old B"));
  await Promise.all([a1, b]);
  assert.equal(h.state.projection.title, "new A");
  assert.equal(h.streams.length, 1);
});

test("explicit empty/unknown project is encoded, never silently changed to default", () => {
  const h = harness();
  assert.equal(h.context.projectEndpoint("projection.json", ""), "./projection.json?project=");
  assert.equal(h.context.projectEndpoint("projection.json", "../bad&project=other"), "./projection.json?project=..%2Fbad%26project%3Dother");
});

test("qualification ceiling labels keep internal and publication boundaries distinct", () => {
  const sourceStart = source.indexOf("function renderProjectionNotices()");
  const sourceEnd = source.indexOf("function renderResultNotes()");
  const elements = new Map();
  const view = {
    projection_state: "live",
    result_state: "internal_review",
    qualification_ceiling: "internal_review",
    stale: false,
    stale_reason: null,
    notice_task_ids: ["task.1"],
    blockers: [],
    warnings: [],
    next_actions: [],
    result_explanation: {
      summary: "结果需复核",
      scientific_boundary: "不能直接作为科学结论",
      qualification_basis: {
        summary: "资格依据不完整",
        missing_checks: ["核对方法适用性"],
        diagnostic_details: [{
          diagnostic_id: "wb.0123456789abcdef01234567",
          severity: "warning",
          scope: "stage",
          task_id: "vasp:task-1",
          stage_id: "stage.analyze",
          source_id: "run.1",
          code: "sampling_not_evaluated",
          message: "统计采样尚未评估",
        }],
      },
    },
  };
  const context = vm.createContext({
    state: { view },
    resultStateLabels: { internal_review: "内部审查" },
    qualificationCeilingLabels: {
      internal_review: "仅限内部审查，不能直接对外发布",
      publication_ready: "已达到发布前核查边界，仍需完成正式发布审查",
    },
    projectionStateLabel: value => value,
    escapeHtml: value => String(value),
    byId(id) {
      if (!elements.has(id)) elements.set(id, { textContent: "", hidden: false, innerHTML: "" });
      return elements.get(id);
    },
  });
  vm.runInContext(source.slice(sourceStart, sourceEnd), context);
  context.renderProjectionNotices();
  assert.equal(elements.get("qualification-ceiling").textContent, "仅限内部审查，不能直接对外发布");
  assert.match(elements.get("qualification-basis").textContent, /资格依据不完整/);
  assert.match(elements.get("qualification-basis").textContent, /统计采样尚未评估/);
  assert.doesNotMatch(elements.get("qualification-basis").textContent, /wb\.0123456789abcdef01234567/);
  assert.doesNotMatch(elements.get("qualification-basis").textContent, /vasp:task-1\/stage\.analyze\/run\.1/);
  assert.match(elements.get("qualification-basis").textContent, /核对方法适用性/);
  view.qualification_ceiling = "publication_ready";
  context.renderProjectionNotices();
  assert.equal(elements.get("qualification-ceiling").textContent, "已达到发布前核查边界，仍需完成正式发布审查");
});

test("queue notices remain visible when the referenced task has no result note", () => {
  const sourceStart = source.indexOf("function renderProjectionNotices()");
  const sourceEnd = source.indexOf("function renderResultNotes()");
  const elements = new Map();
  const view = {
    projection_state: "live",
    result_state: "needs_review",
    qualification_ceiling: "engineering_validation",
    stale: false,
    stale_reason: null,
    notice_task_ids: ["vasp:task.first", "gaussian:task.second"],
    blockers: ["first_blocker", "second_blocker"],
    warnings: [],
    next_actions: ["first_action", "second_action"],
    tasks: [
      { task_id: "vasp:task.first", stages: [{ result_note: null }] },
      { task_id: "gaussian:task.second", stages: [{ result_note: null }] },
    ],
  };
  const context = vm.createContext({
    state: { view },
    resultStateLabels: { needs_review: "需要复核" },
    qualificationCeilingLabels: { engineering_validation: "工程验证" },
    projectionStateLabel: value => value,
    escapeHtml: value => String(value),
    byId(id) {
      if (!elements.has(id)) elements.set(id, { textContent: "", hidden: false, innerHTML: "" });
      return elements.get(id);
    },
  });
  vm.runInContext(source.slice(sourceStart, sourceEnd), context);
  context.renderProjectionNotices();
  assert.match(elements.get("projection-notices").innerHTML, /first_blocker/);
  assert.match(elements.get("projection-notices").innerHTML, /second_action/);
  view.tasks[0].stages[0].result_note = { summary: "已有输出需要核查" };
  context.renderProjectionNotices();
  assert.doesNotMatch(elements.get("projection-notices").innerHTML, /first_blocker/);
});

test("the workbench renders the persisted result boundary explanation", () => {
  assert.match(source, /byId\("result-explanation"\)/);
  assert.match(source, /projection\.result_explanation/);
  assert.match(source, /scientific_boundary/);
  assert.match(source, /qualification_basis/);
  assert.match(source, /diagnostic_details/);
  assert.match(source, /missing_checks/);
});

test("clearing a project releases each old Plotly chart before removing its DOM", () => {
  const order = [];
  const charts = [{ id: "a" }, { id: "b" }];
  const gallery = {
    querySelectorAll: () => charts,
    set innerHTML(value) { order.push("remove"); },
  };
  const context = vm.createContext({
    state: { view: { figures: [] } },
    byId: id => id === "figure-gallery" ? gallery : {},
    window: { Plotly: {} },
    Plotly: { purge(chart) { order.push(chart.id); } },
  });
  context.window.Plotly = context.Plotly;
  const start = source.indexOf("function renderScientificFigures()");
  const end = source.indexOf("\nfunction ", start + 1);
  vm.runInContext(source.slice(start, end), context);
  context.renderScientificFigures();
  assert.deepEqual(order, ["a", "b", "remove"]);
});
