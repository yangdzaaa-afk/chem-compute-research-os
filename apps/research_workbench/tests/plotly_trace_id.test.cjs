const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const start = source.indexOf("function plotlyTraceId(");
const end = source.indexOf("\nfunction ", start + 1);
const context = vm.createContext({});
vm.runInContext(source.slice(start, end), context);

test("real artifact series IDs produce stable selector-safe Plotly identities", () => {
  const inputs = ["wb.297be6373d2014a4585399ae", "wb.9abc", "a.b", "a-b", "a-2e-b", "中文:轨迹 1", "", "🧪"];
  const identities = inputs.map(id => context.plotlyTraceId(id));
  assert.equal(new Set(identities).size, inputs.length);
  identities.forEach((id, i) => {
    assert.match(id, /^[A-Za-z][A-Za-z0-9-]*$/);
    assert.equal(context.plotlyTraceId(inputs[i]), id);
  });
});
