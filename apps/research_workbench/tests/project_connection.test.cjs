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
    state, emptyProjection: empty, sampleProjection: { schema_version: "test" },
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
