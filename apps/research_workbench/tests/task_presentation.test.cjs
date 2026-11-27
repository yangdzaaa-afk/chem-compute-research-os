const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/task-presentation.ts"), "utf8");
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const exportsObject = {};
vm.runInNewContext(compiled, { exports: exportsObject, Intl, Date });
const { formatStatus, formatLocalTime, formatResource, formatDuration, rawValue } = exportsObject;

test("task and scheduler status labels remain concise Chinese while retaining raw details", () => {
  assert.equal(formatStatus("submitted"), "已提交");
  assert.equal(formatStatus("RUNNING"), "运行中");
  assert.equal(formatStatus("Not provided"), "未提供");
  assert.doesNotMatch(formatStatus("CUSTOM_INTERNAL_STATE"), /CUSTOM_INTERNAL_STATE/);
  assert.equal(rawValue("CUSTOM_INTERNAL_STATE"), "CUSTOM_INTERNAL_STATE");
});

test("card timestamps follow the machine timezone and omit ISO offset, seconds and fractions", () => {
  const originalTimezone = process.env.TZ;
  process.env.TZ = "America/New_York";
  try {
    const displayed = formatLocalTime("2026-11-25T14:08:39.538640+00:00");
    assert.match(displayed, /0?9:08/);
    assert.doesNotMatch(displayed, /T14:08|:39|538640|\+00:00/);
    assert.equal(formatLocalTime(null), "未提供");
  } finally {
    if (originalTimezone === undefined) delete process.env.TZ;
    else process.env.TZ = originalTimezone;
  }
});

test("resource summaries describe values without displaying protocol keys or mutating observations", () => {
  const resources = { requested: { cpus: 8, nodes: 1, max_ntasks: 8, whole_node: false, max_walltime_minutes: 60 }, allocated: { cpus: 4, memory_mb: 4096 }, internal_dispatch_token: "hidden-in-normal-card" };
  const original = JSON.stringify(resources);
  const displayed = formatResource(resources);
  assert.match(displayed, /CPU 8/);
  assert.match(displayed, /CPU 4/);
  assert.match(displayed, /节点 1/);
  assert.match(displayed, /1 小时/);
  assert.match(displayed, /4[,.]?096 MB/);
  assert.doesNotMatch(displayed, /max_ntasks|whole_node|memory_mb|internal_dispatch_token|hidden-in-normal-card|[{}]/);
  assert.equal(JSON.stringify(resources), original);
  assert.equal(rawValue(resources), original);
  assert.equal(formatDuration("00:00:03"), "3 秒");
});
