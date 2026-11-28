const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

function compile(name, require_) {
  const source = fs.readFileSync(path.join(__dirname, `../src/${name}.ts`), "utf8");
  const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
  const exports = {};
  vm.runInNewContext(js, { exports, require: require_, Intl, Date, document: { createElement: tag => new Element(tag) }, window: { addEventListener() {}, confirm: () => false }, setTimeout, clearTimeout });
  return exports;
}

class Element {
  constructor(tagName) { this.tagName = tagName; this.children = []; this.attributes = {}; this.dataset = {}; this.className = ""; this.value = ""; this.hidden = false; this._text = ""; this.classList = { add: name => { this.className += ` ${name}`; } }; }
  append(...children) { for (const child of children) { if (child.parent) child.parent.children = child.parent.children.filter(item => item !== child); child.parent = this; this.children.push(child); } }
  replaceChildren(...children) { this.children = []; this._text = ""; this.append(...children); }
  setAttribute(name, value) { this.attributes[name] = value; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(""); }
  set textContent(value) { this._text = String(value ?? ""); this.children = []; }
  get childElementCount() { return this.children.length; }
}
const presentation = compile("task-presentation");
const { TasksPane } = compile("tasks-pane", name => {
  if (name === "./task-presentation") return presentation;
  if (name === "./api") return { errorText: error => error.message || String(error) };
  if (name === "@jupyterlab/apputils") return { InputDialog: { getItem: async () => ({ button: { accept: false } }) } };
  throw new Error(name);
});
const settle = () => new Promise(resolve => setImmediate(resolve));
function all(node) { return [node, ...node.children.flatMap(all)]; }

test("task action feedback appears before POST resolves and never follows another task", async () => {
  const tasks = ["one", "two"].map(task_id => ({ task_id, title: task_id, status: "submitted", available_actions: ["status", "logs"], scheduler: { state: "UNKNOWN", job_id: "44810", query_status: "failed", diagnostics: [{ source_id: "scontrol", failure_class: "timeout" }] } }));
  let accept, complete;
  const api = { get: async () => ({ tasks }), url: (_resource, suffix) => suffix, request: async (_url, method) => method === "POST" ? new Promise(resolve => { accept = resolve; }) : new Promise(resolve => { complete = resolve; }) };
  const host = new Element("section");
  const pane = new TasksPane(host, api, () => {}, () => false, () => {});
  await pane.selectTask("one");
  const request = pane.act(tasks[0], "status");
  assert.match(pane.operationSummary.textContent, /查询状态.*服务已接收/);
  assert.equal(pane.operationPanel.hidden, false);
  const button = all(host).find(node => node.tagName === "button" && node.textContent === "查询状态中…");
  assert.equal(button.disabled, true);
  assert.match(host.textContent, /Slurm 实时查询：查询超时/);
  await pane.selectTask("two");
  assert.equal(pane.operationPanel.hidden, true, "another task must not display the first task's action");
  accept({ operation_id: "operation-one" });
  await request;
  complete({ status: "completed", result: { status: "unknown", blockers: ["slurm_monitor_sources_failed"] } });
  await settle();
  assert.equal(pane.operationPanel.hidden, true);
  await pane.selectTask("one");
  assert.match(pane.operationSummary.textContent, /未取得有效状态/);
  assert.equal(pane.operationPanel.dataset.state, "warning");
  assert.match(pane.operation.textContent, /"completed"/);
  assert.equal(pane.operationDetails.children[0].textContent, "操作技术详情");
});

test("POST failure is visible at the action and releases its busy state", async () => {
  const task = { task_id: "one", status: "submitted", available_actions: ["status"] };
  const api = { get: async () => ({ tasks: [task] }), url: (_resource, suffix) => suffix, request: async () => { throw new Error("本地服务连接失败"); } };
  const pane = new TasksPane(new Element("section"), api, () => {}, () => false, () => {});
  await pane.selectTask("one");
  await pane.act(task, "status");
  assert.equal(pane.operationPanel.hidden, false);
  assert.equal(pane.operationPanel.dataset.state, "error");
  assert.match(pane.operationSummary.textContent, /本地服务连接失败/);
  assert.equal(pane.operations.get("one").pending, false);
});

test("task list shows an observed scheduler failure while identity remains unverified", async () => {
  const task = { task_id: "legacy", title: "旧计算", status: "unknown", phase: "submitted", scheduler: { state: "OUT_OF_MEMORY", query_status: "unverified", identity_verified: false, job_id: "44810" } };
  const pane = new TasksPane(new Element("section"), { get: async () => ({ tasks: [task] }) }, () => {}, () => false, () => {});
  await pane.selectTask("legacy");
  const button = pane.list.children.find(node => node.dataset.taskId === "legacy");
  assert.match(button.textContent, /内存不足/);
  assert.doesNotMatch(button.textContent, /状态未知/);
  assert.match(pane.detail.textContent, /记录身份待核对/);
  assert.match(pane.detail.textContent, /回收、取消等操作仍按原任务条件限制/);
});

test("empty logs show this task's last read failure without leaking it to another task", async () => {
  const tasks = [{ task_id: "one", status: "submitted" }, { task_id: "two", status: "submitted" }];
  const host = new Element("section");
  const pane = new TasksPane(host, { get: async () => ({ tasks }) }, () => {}, () => false, () => {});
  const failedLogRead = { label: "读取日志", pending: false, envelope: { status: "completed", result: { status: "blocked", blockers: ["log_tail_response_invalid"] } } };
  pane.operations.set("one", failedLogRead); pane.logReads.set("one", failedLogRead);
  await pane.selectTask("one");
  const logSection = () => all(host).find(node => node.tagName === "section" && node.children[0]?.textContent === "日志与产物");
  assert.equal(logSection().children[1].textContent, `本次日志读取失败：${presentation.formatDiagnostic("log_tail_response_invalid")}`);
  assert.equal(pane.operationPanel.hidden, false);
  pane.operations.set("one", { label: "查询状态", pending: false, envelope: { status: "completed", result: { status: "completed" } } });
  await pane.refresh();
  assert.match(logSection().children[1].textContent, /本次日志读取失败/);
  await pane.selectTask("two");
  assert.equal(logSection().children[1].textContent, "未提供");
  assert.equal(pane.operationPanel.hidden, true);
});
