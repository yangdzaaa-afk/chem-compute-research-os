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
const { formatStatus, formatLocalTime, formatResource, formatDuration, formatDiagnostic, operationFeedback, rawValue, taskActionReason } = exportsObject;

test("task and scheduler status labels remain concise Chinese while retaining raw details", () => {
  assert.equal(formatStatus("submitted"), "已提交");
  assert.equal(formatStatus("RUNNING"), "运行中");
  assert.equal(formatStatus("observing"), "监测中");
  assert.equal(formatStatus("paused_deadline"), "监控期限已到");
  assert.equal(formatStatus("Not provided"), "未提供");
  assert.doesNotMatch(formatStatus("CUSTOM_INTERNAL_STATE"), /CUSTOM_INTERNAL_STATE/);
  assert.equal(rawValue("CUSTOM_INTERNAL_STATE"), "CUSTOM_INTERNAL_STATE");
});

test("observed legacy jobs retain a clear identity warning without claiming the query returned no records", () => {
  const feedback = operationFeedback("查询状态", { status: "completed", result: { status: "unknown", blockers: ["scheduler_submission_identity_not_bound"] } });
  assert.equal(feedback.severity, "warning");
  assert.equal(feedback.pending, false);
  assert.match(feedback.text, /记录已读取.*归属待核对/);
  assert.doesNotMatch(feedback.text, /未取得有效状态|已完成/);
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

test("query diagnostics name failed sources and preserve the actual observation", () => {
  const errors = [{ source_id: "scontrol", failure_class: "timeout" }, { source_id: "sacct", failure_class: "timeout" }];
  assert.equal(formatDiagnostic(errors), "Slurm 实时查询：查询超时；Slurm 作业账单：查询超时");
  assert.equal(formatDiagnostic("scheduler_submission_identity_not_bound"), "尚未核实该作业与本次提交的身份对应关系");
  assert.equal(formatStatus("OUT_OF_MEMORY"), "内存不足");
  assert.equal(formatStatus("legacy_monitor_not_adopted"), "旧监控尚未接管");
});

test("completed operation transport does not turn unknown or blocked domain results into success", () => {
  const unknown = operationFeedback("查询状态", { status: "completed", result: { status: "unknown", blockers: ["slurm_monitor_sources_failed"], diagnostics: [{ source_id: "scontrol", failure_class: "timeout" }] } });
  assert.equal(unknown.pending, false);
  assert.equal(unknown.severity, "warning");
  assert.match(unknown.text, /未取得有效状态/);
  assert.match(unknown.text, /查询超时/);
  assert.doesNotMatch(unknown.text, /已完成/);
  const blocked = operationFeedback("回收", { status: "completed", result: { status: "blocked", blockers: ["scheduler_terminal_confirmation_required"] } });
  assert.equal(blocked.severity, "warning");
  assert.match(blocked.text, /暂未执行.*尚未确认作业结束/);
  const pending = operationFeedback("查询状态", { status: "running", observation_error: "connection_failed" });
  assert.equal(pending.pending, true);
  assert.match(pending.text, /进度读取暂时中断.*正在重试/);
});

test("disabled actions explain the current task's admission condition", () => {
  const task = { job_id: "44810", can_submit: false, available_actions: ["status", "logs"], action_reasons: { cancel: "作业身份尚未核实，当前仅可读取状态。" } };
  assert.equal(taskActionReason(task, "status"), "");
  assert.match(taskActionReason(task, "cancel"), /身份尚未核实/);
  assert.match(taskActionReason(task, "collect"), /尚未确认作业结束/);
  assert.match(taskActionReason(task, "prepare"), /已绑定作业/);
  assert.match(taskActionReason(task, "submit"), /有效检查/);
});
