const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const WorkbenchTaskScope = require("../task_scope.js");

test("existing source details show separate analysis roles and retain the scientific boundary", () => {
  const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
  const context = { WorkbenchTaskScope, escapeHtml: s => String(s).replaceAll("<", "&lt;") };
  vm.createContext(context);
  vm.runInContext(source.slice(source.indexOf("function outputSourcesHtml("), source.indexOf("function renderResults(")), context);
  const item = { output_identity: { "rdf.xvg": { sha256: "a".repeat(64), bytes: 80 } },
    output_origin: "collected", analysis_input_identity: {
      source: { sha256: "b".repeat(64), bytes: 100 },
      tpr: { sha256: "c".repeat(64), bytes: 50 },
      "<script>": { sha256: "d".repeat(64), bytes: 10 },
    } };
  const html = context.outputSourcesHtml(item);
  assert.match(html, /分析源文件（轨迹或能量）/);
  assert.match(html, /拓扑与运行参数（TPR）/);
  assert.ok(html.includes("b".repeat(64)) && html.includes("c".repeat(64)));
  assert.match(html, /不提供不可变快照/);
  assert.match(html, /不证明轨迹属于某次作业/);
  assert.ok(!html.includes("<script>"));
  assert.match(context.outputSourcesHtml({ ...item, analysis_input_identity: {} }), /分析输入哈希未登记/);
});
