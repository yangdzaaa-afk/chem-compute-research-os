const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const bootstrap = source.slice(source.indexOf("async function connectWorkbench()"));

function openSnapshot(text) {
  const empty = { workspace_id: "empty", tasks: [], projection_state: "unavailable" };
  const state = { projection: { workspace_id: "demo" } };
  let rendered;
  const context = vm.createContext({
    state, emptyProjection: empty, sampleProjection: { schema_version: "test-schema" },
    byId: () => ({ textContent: text }),
    render: () => { rendered = state.projection; },
    fetch: () => { throw new Error("Snapshot must not fetch"); },
    EventSource: class { constructor() { throw new Error("Snapshot must not subscribe"); } },
    console: { error: () => {} },
  });
  vm.runInContext(bootstrap, context);
  return { state, rendered, empty };
}

test("standalone snapshot opens its own exact data without any service calls", () => {
  const projection = { schema_version: "test-schema", workspace_id: "real-md", title: "MD", tasks: [], figures: [], structures: [], energy_path: [], energy_series: [], raw_results: [] };
  const result = openSnapshot(JSON.stringify({ manifest: { schema_version: "chem_compute.ops.workbench_report.v1" }, projection }));
  assert.equal(result.state.reportMode, true);
  assert.equal(result.rendered.workspace_id, "real-md");
  assert.equal(result.state.serviceMode, undefined);
});

test("damaged or unsupported snapshot never substitutes illustrative results", () => {
  for (const data of ["broken", "{}", '{"projection":{"schema_version":"unknown"}}', JSON.stringify({ manifest: { schema_version: "chem_compute.ops.workbench_report.v1" }, projection: { schema_version: "test-schema" } })]) {
    const result = openSnapshot(data);
    assert.equal(result.rendered, result.empty);
    assert.match(result.state.dataSource, /报告数据损坏/);
    assert.notEqual(result.rendered.workspace_id, "demo");
  }
});
