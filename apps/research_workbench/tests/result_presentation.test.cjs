const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const start = source.indexOf("const diagnosticLabels = {");
const end = source.indexOf("function projectionStateLabel(");

test("task attention uses a short diagnostic label instead of an unexplained unknown badge", () => {
  const context = vm.createContext({});
  vm.runInContext(source.slice(start, end), context);
  const reason = context.taskAttentionReason({
    status: "unknown",
    blockers: [],
    warnings: [],
    stages: [{ blockers: ["scheduler_submission_identity_not_bound"], warnings: [] }],
  });
  assert.equal(reason, "调度身份待绑定");
  assert.equal(context.diagnosticLabel("authorization_resource_scope_missing"), "资源范围未确认");
  assert.match(source, /analyzed:\s*"解析完成"/);
});

test("long result explanation and figure source notes are collapsed by default", () => {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  assert.match(html, /<details class="status-detail">/);
  assert.match(html, /<summary>状态说明与诊断<\/summary>/);
  assert.match(source, /<details class="figure-source"><summary>图表说明与来源<\/summary>/);
  assert.match(source, /figure\.output_origin/);
  assert.match(source, /figure\.parser_contract/);
});

test("narrow results view stacks the task rail above full-width content", () => {
  const css = fs.readFileSync(path.join(__dirname, "../styles.css"), "utf8");
  assert.match(css, /@media \(max-width: 900px\) \{[\s\S]*?\.app-shell \{ grid-template-columns: minmax\(0, 1fr\); \}/);
  assert.match(css, /\.sidebar \{ max-height: 42vh; overflow: auto;/);
  assert.match(css, /\.topbar-status \{ width: 100%; min-width: 0; max-width: none;/);
});
