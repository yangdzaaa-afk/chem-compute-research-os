"use strict";
// Stage-0 browser integration: genuine upstream widgets against an in-memory
// Contents/canonical-geometry service. This proves UI seams, not scientific I/O
// or scheduler execution; those are tested against production Python services.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const crypto = require("node:crypto");
const http = require("node:http");
const { chromium } = require("@playwright/test");

const root = path.resolve(__dirname, "..");
const evidence = process.env.CHEM_COMPUTE_FRONTEND_EVIDENCE || fs.mkdtempSync(path.join(os.tmpdir(), "chem-workbench-ui-"));
fs.mkdirSync(evidence, { recursive: true });
const projectId = "project.111111111111111111111111";
const secondProjectId = "project.222222222222222222222222";
const files = new Map([
  ["notes.txt", "disk original\n"],
  ["close-test.txt", "close fixture\n"],
  ["INCAR", "ENCUT = 400\nCUSTOM_UNKNOWN = keep-me\n# preserve comment\n"],
  ["retry.in", "ENCUT = 300\n"],
  ["POSCAR", "Stage-0 fixture\n1\n3 0 0\n0 3 0\n0 0 3\nSi O\n1 1\nCartesian\n0 0 0\n1.5 1.5 1.5\n"]
]);
const directories = new Set(["", "models", "models/empty"]);
files.set("models/POSCAR", files.get("POSCAR"));
const requestLog = [], networks = [], errors = [], sse = new Set();
const checkpoints = new Map();
let raceOnMetadata = false;
let delaySaveOnce = false;
let releaseSave = null;
let hubOutage = false;
let hubAuthorityOutage = false;
let directoryOutage = false;
let delayDirectoryOnce = false;
let releaseDirectory = null;
let filesWritable = true;
let parameterOutage = false;
const sha = value => crypto.createHash("sha256").update(value).digest("hex");
const now = () => new Date().toISOString();
const taskTimestamp = "2026-11-25T14:08:39.538640+00:00";
const projects = [projectId, secondProjectId].map((id, index) => ({ id, name: `隔离集成项目 ${index + 1}`, root: `/stage-0-memory-mock/project-${index + 1}`, engines: ["vasp", "gaussian"], capabilities: { task_actions: ["check", "prepare", "submit", "status", "logs", "collect", "analyze", "reconcile", "recover"] } }));
const unavailableProjects = [1, 2].map(index => ({ id: `historical-${index}`, name: `旧项目 ${index}`, root: `/stage-0-memory-mock/removed-${index}`, availability: "unavailable", error: "directory_removed" }));
const task = { task_id: "ui-fixture", title: "阶段0任务", engine: "vasp", status: "prepared", updated_at: taskTimestamp, input_revision: "rev-stage-0", can_submit: true, check_stale: false, check: { status: "passed" }, scientific_qualification: "not_evaluated", job_id: "42", scheduler: { state: "RUNNING", job_id: "42", partition: "fixture", source: "mock scheduler", observed_at: taskTimestamp, stale: false, requested: { cpus: 8, nodes: 1, partition: "fixture", max_ntasks: 8, whole_node: false, max_walltime_minutes: 60 }, allocated: { cpus: 4, nodes: 1 }, elapsed: "00:00:03", time_limit: "00:01:00" }, monitor: { status: "running", deadline: null, stale: false }, logs: { source: "mock-output", truncated: true, observed_at: now(), text: "fixture log only" } };
let geometry = { symbols: ["Si", "O"], positions: [[0, 0, 0], [1.5, 1.5, 1.5]], cell: [[3, 0, 0], [0, 3, 0], [0, 0, 3]], pbc: [true, true, true], site_ids: ["site:0", "site:1"] };
function model(filename, content = true) {
  if (directories.has(filename)) {
    const children = [...directories, ...files.keys()].filter(name => name && path.posix.dirname(name) === (filename || "."));
    return { name: path.posix.basename(filename), path: filename, type: "directory", content: content ? children.map(name => model(name, false)) : null, format: content ? "json" : null, mimetype: null, writable: true, created: now(), last_modified: now(), hash: content ? null : sha(children.join("\n")), hash_algorithm: content ? null : "sha256" };
  }
  const text = files.get(filename);
  if (text === undefined) return null;
  return { name: path.posix.basename(filename), path: filename, type: "file", content: content ? text : null, format: content ? "text" : null, mimetype: "text/plain", writable: filesWritable, size: Buffer.byteLength(text), created: now(), last_modified: now(), hash: sha(text), hash_algorithm: "sha256" };
}
function structure(filename) { return { ...geometry, path: filename, engine: "vasp", format: "vasp", source_sha256: sha(files.get(filename)), editable: true, blockers: [], metadata: { coordinates: "cartesian", length_unit: "angstrom", stage_0_mock: true } }; }
function parameters(filename) { return { path: filename, engine: "vasp", writable: filesWritable, source_sha256: sha(files.get(filename)), raw_text: files.get(filename), fields: [{ key: "ENCUT", value: files.get(filename).match(/ENCUT\s*=\s*(\S+)/)[1], unit: "eV", editable: true }], blockers: [] }; }
function emit(type, data) { for (const response of sse) response.write(`id: ${Date.now()}\nevent: ${type}\ndata: ${JSON.stringify({ project_id: projectId, ...data })}\n\n`); }
function json(response, value, status = 200) { response.writeHead(status, { "Content-Type": "application/json" }); response.end(JSON.stringify(value)); }
async function body(request) { const chunks = []; for await (const chunk of request) chunks.push(chunk); const text = Buffer.concat(chunks).toString(); return text ? JSON.parse(text) : {}; }
function conflict(response, expected, current) { json(response, { detail: { code: "file_version_conflict", message: "The disk changed; browser draft was preserved.", expected_sha256: expected, current_sha256: current } }, 409); }

const server = http.createServer(async (request, response) => {
  try {
    const url = new URL(request.url, "http://localhost");
    const payload = request.method === "GET" ? null : await body(request);
    requestLog.push({ method: request.method, path: url.pathname + url.search, body: payload });
    if (["/api/events", "/events"].includes(url.pathname)) { response.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" }); response.write(": connected\n\n"); sse.add(response); request.on("close", () => sse.delete(response)); return; }
    if (["/api/health", "/health"].includes(url.pathname)) return json(response, { status: "ok" });
    if (url.pathname === "/api/projects") return hubOutage ? json(response, { error: "deliberate_hub_outage" }, 503) : hubAuthorityOutage ? json(response, { projects: [], catalog_errors: [{ source: "postgresql", error: "catalog_authority_unavailable" }] }) : json(response, { projects: [...projects, ...unavailableProjects] });
    if (url.pathname === "/api/tasks") return hubOutage ? json(response, { error: "deliberate_hub_outage" }, 503) : hubAuthorityOutage ? json(response, { tasks: [], project_errors: [{ source: "postgresql", error: "catalog_authority_unavailable" }] }) : json(response, { tasks: [...projects.map(project => ({ ...task, project_id: project.id, project_name: project.name, project_root: project.root })), { task_id: "local-prepared", title: "正常本地准备", status: "prepared", engine: "gaussian", job_ids: [], stale: true, scheduler: { state: "Not provided", observed_at: null, stale: true }, project_id: projectId, project_name: projects[0].name, project_root: projects[0].root }], project_errors: [] });
    if (url.pathname === "/projects") return json(response, { schema_version: "chem_compute.ops.workbench_projects.v1", default_project: projectId, projects: projects.map(project => ({ project_id: project.id, title: project.name })) });
    if (url.pathname === "/projection.json") return json(response, { schema_version: "chem_compute.ops.research_workbench.v1", workspace_id: projectId, title: "阶段0已有结果组件", projection_state: "live", result_state: "unavailable", qualification_ceiling: "not_evaluated", updated_at: now(), tasks: [{ task_id: task.task_id, title: task.title, status: "running", stages: [] }], raw_results: [], figures: [], structures: [], energy_path: [], energy_series: [], blockers: [], warnings: [] });
    if (url.pathname.startsWith("/api/operations/")) return json(response, { operation_id: "fixture-op", status: "completed", result: { stage_0_mock: true } });
    const match = url.pathname.match(/^\/api\/projects\/([^/]+)\/(contents|structures|parameters|tasks|config)\/?(.*)$/);
    if (match) {
      const [, project, resource, encoded] = match;
      const filename = decodeURIComponent(encoded).replace(/\/$/, "");
      if (![projectId, secondProjectId].includes(project)) return json(response, {}, 404);
      if (resource === "config") return json(response, { profile: {}, leases: [], lease_schema: {}, blockers: [] });
      if (resource === "tasks") {
        if (request.method === "POST") return json(response, { operation_id: "fixture-op" }, 202);
        return json(response, filename ? { events: [{ event_type: "fixture-only", task_id: task.task_id }] } : { tasks: [task] });
      }
      if (resource === "structures") {
        if (request.method === "GET") return json(response, structure(filename));
        if (payload.base_sha256 !== sha(files.get(filename))) return conflict(response, payload.base_sha256, sha(files.get(filename)));
        const oldIds = payload.geometry.site_ids;
        const scientificGeometry = { ...payload.geometry }; delete scientificGeometry.site_ids;
        const bytes = JSON.stringify(scientificGeometry);
        geometry = { ...payload.geometry, site_ids: oldIds.map((_id, index) => `saved-site:${sha(bytes)}:${index}`) };
        files.set(payload.save_as || filename, bytes);
        const value = structure(payload.save_as || filename); value.metadata.site_id_mapping = Object.fromEntries(oldIds.map((id, index) => [id, geometry.site_ids[index]]));
        json(response, value); emit("file.changed", { path: payload.save_as || filename, hash: value.source_sha256 }); return;
      }
      if (resource === "parameters") {
        // Production registry restricts an explicit engine to that adapter.
        // All parameter fixtures here contain VASP data; do not let a stale
        // selector silently succeed when the real backend would reject it.
        if (url.searchParams.has("engine") && url.searchParams.get("engine") !== "vasp") return json(response, { message: "parameters_format_not_supported" }, 422);
        if (request.method === "GET") {
          if (parameterOutage && filename === "retry.in") return json(response, { message: "deliberate_parameter_outage" }, 503);
          return json(response, parameters(filename));
        }
        if (payload.base_sha256 !== sha(files.get(filename))) return conflict(response, payload.base_sha256, sha(files.get(filename)));
        files.set(filename, payload.raw_text ?? files.get(filename).replace(/ENCUT\s*=\s*\S+/, `ENCUT = ${payload.updates.ENCUT}`));
        json(response, parameters(filename)); emit("file.changed", { path: filename, hash: sha(files.get(filename)) }); return;
      }
      const checkpoint = filename.match(/^(.*)\/checkpoints(?:\/([^/]+))?$/);
      if (checkpoint) {
        const [, file, id] = checkpoint;
        if (request.method === "GET") return json(response, [...checkpoints.values()].filter(cp => cp.path === file).map(({ content, path: ignored, ...cp }) => cp));
        if (request.method === "DELETE") { checkpoints.delete(id); response.writeHead(204); response.end(); return; }
        if (id) {
          if (payload.base_sha256 !== sha(files.get(file))) return conflict(response, payload.base_sha256, sha(files.get(file)));
          files.set(file, checkpoints.get(id).content); emit("file.changed", { path: file, hash: sha(files.get(file)) }); response.writeHead(204); response.end(); return;
        }
        const value = { id: `cp-${checkpoints.size + 1}`, last_modified: now() }; checkpoints.set(value.id, { ...value, path: file, content: files.get(file) }); return json(response, value, 201);
      }
      if (request.method === "GET") {
        if (directories.has(filename)) {
          if (directoryOutage) return json(response, { message: "deliberate_contents_outage" }, 503);
          if (delayDirectoryOnce) { delayDirectoryOnce = false; await new Promise(resolve => { releaseDirectory = resolve; }); }
        }
        const value = model(filename, url.searchParams.get("content") !== "0");
        if (!value) return json(response, { message: "not found" }, 404);
        if (url.searchParams.get("download") === "1") { response.writeHead(200, { "Content-Type": "application/octet-stream", "Content-Disposition": `attachment; filename="${path.basename(filename)}"` }); response.end(files.get(filename)); return; }
        json(response, value);
        if (raceOnMetadata && filename === "notes.txt" && url.searchParams.get("content") === "0") {
          raceOnMetadata = false; files.set(filename, "Agent changed after metadata GET\n"); emit("file.changed", { path: filename, hash: sha(files.get(filename)) });
        }
        return;
      }
      if (request.method === "PUT") {
        const current = files.has(filename) ? sha(files.get(filename)) : null;
        if (payload.base_sha256 !== current) return conflict(response, payload.base_sha256, current);
        files.set(filename, payload.format === "base64" ? Buffer.from(payload.content, "base64").toString() : payload.content);
        if (delaySaveOnce) { delaySaveOnce = false; await new Promise(resolve => { releaseSave = resolve; }); }
        json(response, model(filename)); emit("file.changed", { path: filename, hash: sha(files.get(filename)) }); return;
      }
      if (request.method === "POST") {
        const target = payload.copy_from ? `${path.basename(payload.copy_from)}-Copy` : "untitled.txt";
        files.set(target, payload.copy_from ? files.get(payload.copy_from) : ""); return json(response, model(target), 201);
      }
      if (request.method === "PATCH") {
        if (payload.base_sha256 !== sha(files.get(filename))) return conflict(response, payload.base_sha256, sha(files.get(filename)));
        files.set(payload.path, files.get(filename)); files.delete(filename); return json(response, model(payload.path));
      }
      if (request.method === "DELETE") {
        if (url.searchParams.get("base_sha256") !== sha(files.get(filename))) return conflict(response, url.searchParams.get("base_sha256"), sha(files.get(filename)));
        files.delete(filename); response.writeHead(204); response.end(); return;
      }
    }
    const relative = url.pathname === "/" ? "workbench.html" : url.pathname.replace(/^\/(?:results\/)?/, "");
    const filename = path.join(root, relative);
    if (!filename.startsWith(root + path.sep) || !fs.existsSync(filename) || !fs.statSync(filename).isFile()) return json(response, { message: "unhandled mock URL" }, 404);
    const types = { ".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".woff": "font/woff", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
    response.writeHead(200, { "Content-Type": types[path.extname(filename)] || "application/octet-stream" }); fs.createReadStream(filename).pipe(response);
  } catch (error) { errors.push(error.stack); json(response, { message: error.message }, 500); }
});

async function run() {
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const executable = process.env.CHEM_COMPUTE_BROWSER || (fs.existsSync(chromium.executablePath()) ? chromium.executablePath() : "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");
  const browser = await chromium.launch({ executablePath: executable, headless: true, args: ["--enable-unsafe-swiftshader"] });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN", timezoneId: "America/New_York" });
  const page = await context.newPage();
  page.on("pageerror", error => errors.push(error.stack));
  page.on("console", async msg => {
    if (msg.type() !== "error") return;
    const args = await Promise.all(msg.args().map(arg => arg.evaluate(value => value instanceof Error ? value.stack : String(value)).catch(() => msg.text())));
    const text = args.join(" ") || msg.text();
    // The deliberate CAS-race response is expected to surface as a network
    // resource error in Chrome; application/runtime errors remain failures.
    if (/Failed to load resource.*(?:409|404)/.test(text) || /Failed to load resource.*503/.test(text) && /\/api\/(?:(?:projects|tasks)$|projects\/[^/]+\/(?:contents(?:\/|$)|parameters\/retry\.in(?:\?|$)))/.test(msg.location().url)) return;
    if (!errors.includes(text)) errors.push(text);
  });
  await page.route("**/*", route => {
    const url = route.request().url(); networks.push(url);
    if (!url.startsWith(origin + "/") && !url.startsWith("data:")) { errors.push(`Unexpected external request: ${url}`); return route.abort(); }
    return route.continue();
  });
  async function captureNarrowLayout(filename, width = 820) {
    const originalViewport = page.viewportSize();
    try {
      await page.setViewportSize({ width, height: 759 });
      await page.waitForFunction(async () => {
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        return [...document.querySelectorAll(".wb-document-header")].filter(header => header.getClientRects().length).every(header => {
        const bounds = header.getBoundingClientRect();
        const detail = header.closest(".wb-file-content").querySelector(".wb-file-detail").getBoundingClientRect();
        return detail.top >= bounds.bottom - 1 && [...header.querySelectorAll("button")].filter(button => button.getClientRects().length).every(button => {
          const rect = button.getBoundingClientRect();
          return rect.left >= bounds.left - 1 && rect.right <= bounds.right + 1 && rect.top >= bounds.top - 1 && rect.bottom <= bounds.bottom + 1;
        });
        });
      });
      const layout = await page.evaluate(async () => {
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const buttons = [...document.querySelectorAll(".wb-toolbar button, .wb-workspace-modes button, .wb-hub-toolbar button, .wb-hub-counts button, .wb-header button, .jp-Toolbar button")].flatMap(button => {
          const rect = button.getBoundingClientRect();
          if (!button.getClientRects().length || getComputedStyle(button).visibility === "hidden" || rect.width <= 0 || rect.height <= 0 || rect.bottom <= 0 || rect.top >= innerHeight || rect.right <= 0 || rect.left >= innerWidth) return [];
          return [{ label: button.textContent.trim() || button.getAttribute("aria-label") || button.title, left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom }];
        });
        const overlaps = [];
        for (let first = 0; first < buttons.length; first++) {
          for (let second = first + 1; second < buttons.length; second++) {
            const a = buttons[first], b = buttons[second];
            if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) overlaps.push([a.label, b.label]);
          }
        }
        const nativeToolbars = [...document.querySelectorAll(".wb-filebrowser .jp-Toolbar")].filter(toolbar => toolbar.getClientRects().length).map(toolbar => {
          const rect = toolbar.getBoundingClientRect();
          const pane = toolbar.closest(".wb-filebrowser").getBoundingClientRect();
          const items = [...toolbar.querySelectorAll(".jp-Toolbar-item")].filter(item => item.getClientRects().length && item.getBoundingClientRect().width > 0).map(item => {
            const bounds = item.getBoundingClientRect();
            return { label: item.textContent.trim() || item.title, left: bounds.left, right: bounds.right, top: bounds.top, bottom: bounds.bottom };
          });
          return { left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, pane: { left: pane.left, right: pane.right, top: pane.top, bottom: pane.bottom }, items };
        });
        const documentHeaders = [...document.querySelectorAll(".wb-document-header")].filter(header => header.getClientRects().length).map(header => {
          const bounds = header.getBoundingClientRect();
          const overflow = [...header.querySelectorAll("button")].filter(button => button.getClientRects().length).filter(button => {
            const rect = button.getBoundingClientRect();
            return rect.left < bounds.left - 1 || rect.right > bounds.right + 1 || rect.top < bounds.top - 1 || rect.bottom > bounds.bottom + 1;
          }).map(button => button.textContent.trim());
          const detail = header.closest(".wb-file-content").querySelector(".wb-file-detail").getBoundingClientRect();
          return { overflow, contentOverlaps: detail.top < bounds.bottom - 1 };
        });
        return { viewportWidth: innerWidth, bodyWidth: document.body.scrollWidth, documentWidth: document.documentElement.scrollWidth, buttonCount: buttons.length, overlaps, nativeToolbars, documentHeaders };
      });
      assert.ok(layout.bodyWidth <= layout.viewportWidth + 1 && layout.documentWidth <= layout.viewportWidth + 1, `${filename}: body has no horizontal overflow at ${width}px: ${JSON.stringify(layout)}`);
      assert.ok(layout.buttonCount > 0, `${filename}: visible toolbar buttons were inspected`);
      assert.deepEqual(layout.overlaps, [], `${filename}: visible toolbar buttons do not overlap at ${width}px`);
      for (const header of layout.documentHeaders) {
        assert.deepEqual(header.overflow, [], `${filename}: all document actions remain inside their header after resizing`);
        assert.equal(header.contentOverlaps, false, `${filename}: the document does not overlap its header`);
      }
      for (const toolbar of layout.nativeToolbars) {
        assert.ok(toolbar.left >= toolbar.pane.left - 1 && toolbar.right <= toolbar.pane.right + 1 && toolbar.top >= toolbar.pane.top - 1 && toolbar.bottom <= toolbar.pane.bottom + 1, `${filename}: native toolbar stays inside the directory pane`);
        for (const item of toolbar.items) assert.ok(item.left >= toolbar.left - 1 && item.right <= toolbar.right + 1 && item.top >= toolbar.top - 1 && item.bottom <= toolbar.bottom + 1, `${filename}: native file action stays inside its toolbar: ${JSON.stringify({ toolbar, item })}`);
      }
      await page.screenshot({ path: path.join(evidence, filename) });
    } finally {
      await page.setViewportSize(originalViewport);
    }
  }
  try {
    await page.goto(origin);
    await page.locator(".wb-hub").waitFor({ state: "visible" });
    await page.waitForFunction(() => document.querySelectorAll(".wb-hub-task").length === 3);
    assert.equal(await page.getByLabel("当前项目").locator("option").count(), 3, "top menu contains overview and two available projects, no removed history");
    assert.equal(await page.locator(".wb-hub-unavailable-projects .wb-hub-project").count(), 2, "removed projects remain in the folded catalog");
    assert.equal(await page.locator('.wb-hub-task[data-task-id="ui-fixture"]').count(), 2, "same task ID is scoped to each project in the hub");
    const taskCard = page.locator(`.wb-hub-task[data-project-id="${projectId}"][data-task-id="ui-fixture"]`);
    const cardText = await taskCard.innerText();
    assert.match(cardText, /已准备/);
    assert.match(cardText, /运行中/);
    assert.match(cardText, /CPU 8/);
    assert.match(cardText, /节点 1/);
    assert.match(cardText, /最多任务数 8/);
    assert.match(cardText, /分区 fixture/);
    assert.match(cardText, /(?:最长)?时限 1 小时/);
    assert.match(cardText, /2026[\/.-]11[\/.-]25/);
    assert.match(cardText, /09:08/);
    assert.doesNotMatch(cardText, /prepared|RUNNING|not_evaluated|Not provided|max_ntasks|whole_node|partition|\"cpus\"|2026-11-25T14:08|\.538640/);
    const preparedCard = page.locator('.wb-hub-task[data-task-id="local-prepared"]');
    assert.match(await preparedCard.innerText(), /已准备/);
    assert.match(await preparedCard.innerText(), /尚未提交 \/ 尚无调度器采样/);
    assert.equal(await preparedCard.locator(".wb-hub-attention").count(), 0, "no scheduler sample is normal before submission, not an expired-job alert");
    await page.screenshot({ path: path.join(evidence, "project-hub.png") });
    await captureNarrowLayout("project-hub-820.png");
    await page.getByRole("button", { name: "记录为运行中 2", exact: true }).click();
    assert.match(await page.locator(".wb-hub-task").first().innerText(), /3 秒/);
    assert.match(await page.locator(".wb-hub-task").first().innerText(), /mock scheduler/);
    await page.getByRole("button", { name: "记录为失败 0", exact: true }).click();
    assert.equal(await page.locator(".wb-hub-task").count(), 0);
    await page.getByRole("button", { name: "全部任务 3", exact: true }).click();
    delayDirectoryOnce = true;
    await page.getByLabel("当前项目").selectOption(projectId);
    await page.locator('.wb-workspace:not([hidden]) .wb-directory-status[data-state="loading"]').waitFor();
    await page.waitForFunction(() => document.querySelector('.wb-filebrowser[aria-busy="true"]'));
    assert.ok(releaseDirectory); releaseDirectory(); releaseDirectory = null;
    const fileRows = name => page.locator(".wb-workspace:not([hidden]) .jp-DirListing-item").filter({ hasText: name });
    const fileToolbar = page.locator('.wb-workspace:not([hidden]) .wb-editor-toolbar');
    for (const name of ["保存", "另存为", "查看磁盘差异", "重新读取", "记录检查点", "恢复检查点", "删除检查点"]) {
      assert.equal(await fileToolbar.getByRole("button", { name, exact: true }).isDisabled(), true, `${name} requires an open text document`);
    }
    await page.locator('.wb-workspace:not([hidden]) .wb-file-empty').waitFor({ state: "visible" });
    await fileRows("models").dblclick();
    await fileRows("empty").click();
    assert.equal(requestLog.filter(request => /\/(?:structures|parameters)\//.test(request.path)).length, 0, "selecting a directory never opens it as scientific input");
    await page.keyboard.press("Enter");
    await page.locator('.wb-workspace:not([hidden]) .wb-directory-status[data-state="empty"]').waitFor();
    assert.equal(await page.locator('.wb-workspace:not([hidden]) .lm-DockPanel .lm-TabBar-tab').count(), 0, "directories never open as text-editor tabs");
    const crumbs = page.locator('.wb-workspace:not([hidden]) .jp-BreadCrumbs');
    await crumbs.getByText("models", { exact: true }).click();
    await fileRows("empty").waitFor();
    await crumbs.dblclick();
    const address = page.getByLabel("项目目录地址", { exact: true });
    await address.fill(projects[0].root + "/models/empty"); await address.press("Enter");
    await page.locator('.wb-workspace:not([hidden]) .wb-directory-status[data-state="empty"]').waitFor();
    await crumbs.dblclick();
    const writesBeforeAddress = requestLog.filter(request => request.method !== "GET").length;
    await address.fill("../outside"); await address.press("Enter");
    await page.locator('.wb-directory-address-error:visible').waitFor();
    assert.equal(requestLog.filter(request => request.path.includes("outside")).length, 0, "an out-of-project address never reaches the file API");
    await address.press("Escape");
    assert.equal(requestLog.filter(request => request.method !== "GET").length, writesBeforeAddress);
    await page.locator('.wb-workspace:not([hidden]) .jp-BreadCrumbs span').first().click();
    await fileRows("models").click({ button: "right" });
    // Lumino's native menu exposes the shortcut glyph as part of the
    // accessible name in some JupyterLab builds; target the rendered item
    // text so this assertion covers the actual user-visible command.
    await page.locator(".lm-Menu-item").filter({ hasText: "打开" }).first().click();
    await fileRows("empty").waitFor();
    directoryOutage = true;
    await page.locator('.wb-workspace:not([hidden]) .jp-ToolbarButtonComponent-label').filter({ hasText: /^刷新$/ }).click();
    await page.locator('.wb-workspace:not([hidden]) .wb-directory-status[data-state="error"]').waitFor();
    assert.match(await page.locator('.wb-workspace:not([hidden]) .wb-directory-status').innerText(), /读取失败/);
    directoryOutage = false;
    await page.getByRole("button", { name: "重新读取目录", exact: true }).click();
    await page.locator('.wb-workspace:not([hidden]) .wb-directory-status[data-state="ready"]').waitFor({ state: "attached" });
    await fileRows("POSCAR").click();
    await page.locator(".wb-weas-stage canvas").first().waitFor();
    assert.equal(await page.locator('.wb-workspace:not([hidden]) .wb-filebrowser').isVisible(), true, "the same project directory stays beside the structure viewer");
    assert.equal(await page.locator('.wb-workspace:not([hidden]) .wb-view-structure').isVisible(), true, "one click on POSCAR opens its structure directly");
    await page.getByRole("button", { name: "选择结构文件", exact: true }).click();
    const structureDialog = page.locator(".jp-Dialog");
    await structureDialog.locator(".jp-DirListing-item").filter({ hasText: "POSCAR" }).click();
    await structureDialog.locator(".jp-Dialog-button.jp-mod-accept").click();
    await page.locator(".wb-weas-stage canvas").first().waitFor();
    assert.equal(requestLog.filter(request => request.method === "PUT").length, 0, "selecting and displaying a structure never writes input bytes");
    await page.getByRole("button", { name: "项目文件", exact: true }).click();
    await page.locator('.wb-workspace:not([hidden]) .jp-BreadCrumbs span').first().click();
    await page.locator(".wb-workspace:not([hidden]) .jp-DirListing-item").filter({ hasText: "notes.txt" }).click();
    const editor = page.locator(".cm-content:visible"); await editor.waitFor();
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.title.includes("SHA-256"));
    await editor.click();
    await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("browser explicit save\n");
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("未保存"));
    assert.equal(files.get("notes.txt"), "disk original\n");
    assert.equal(requestLog.filter(request => request.method === "PUT").length, 0);
    await fileRows("POSCAR").click();
    await page.locator('.wb-workspace:not([hidden]) .wb-view-structure:not([hidden])').waitFor({ state: "visible" });
    await fileRows("notes.txt").click();
    await editor.waitFor();
    assert.match(await editor.innerText(), /browser explicit save/);
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("未保存"));
    assert.equal(requestLog.filter(request => request.method === "PUT").length, 0, "switching files and display modes keeps the text draft without saving it");
    await page.getByRole("button", { name: "保存", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("已保存 notes.txt"));
    assert.equal(files.get("notes.txt"), "browser explicit save\n");
    const savedHash = sha(files.get("notes.txt"));
    await fileRows("close-test.txt").click();
    await page.waitForFunction(() => document.querySelector('.cm-content') && [...document.querySelectorAll('.cm-content')].some(node => node.getClientRects().length && node.textContent.includes("close fixture")));
    await editor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("unsaved close draft\n");
    const closeTab = page.getByRole("button", { name: "关闭 close-test.txt", exact: true });
    await closeTab.click();
    const closeDialog = page.locator('.jp-Dialog');
    await closeDialog.getByRole("button", { name: "Cancel", exact: true }).click();
    assert.match(await editor.innerText(), /unsaved close draft/);
    await closeTab.click(); await closeDialog.getByRole("button", { name: "Discard changes to file", exact: true }).click();
    await closeTab.waitFor({ state: "detached" });
    await page.waitForFunction(() => document.querySelector('.wb-file-status')?.textContent.includes("notes.txt"));
    assert.match(await editor.innerText(), /browser explicit save/);
    assert.equal(files.get("close-test.txt"), "close fixture\n", "discarding a tab never saves its draft");
    const browserPane = page.locator('.wb-workspace:not([hidden]) .wb-filebrowser');
    const handle = page.locator('.wb-workspace:not([hidden]) .wb-file-panel > .lm-SplitPanel-handle:visible');
    const handleBox = await handle.boundingBox();
    await page.mouse.move(handleBox.x + handleBox.width / 2, handleBox.y + handleBox.height / 2);
    await page.mouse.down(); await page.mouse.move(560, handleBox.y + handleBox.height / 2, { steps: 12 }); await page.mouse.up();
    assert.ok((await browserPane.boundingBox()).width > 440, "the file directory can grow beyond the previous width cap");
    const expandedWidth = (await browserPane.boundingBox()).width;
    for (const width of [839, 1101, 1440]) await captureNarrowLayout(`wide-directory-${width}.png`, width);
    await page.getByRole("button", { name: "收起目录", exact: true }).click();
    assert.equal(await browserPane.isVisible(), false);
    assert.ok((await page.locator('.wb-workspace:not([hidden]) .wb-file-content').boundingBox()).width > 1400, "the editor uses the full workspace when the directory is collapsed");
    await page.getByRole("button", { name: "展开目录", exact: true }).click();
    assert.ok(Math.abs((await browserPane.boundingBox()).width - expandedWidth) < 8, "expanding restores the dragged directory width");
    const restoredHandle = await handle.boundingBox();
    await page.mouse.move(restoredHandle.x + restoredHandle.width / 2, restoredHandle.y + restoredHandle.height / 2);
    await page.mouse.down(); await page.mouse.move(75, restoredHandle.y + restoredHandle.height / 2, { steps: 12 }); await page.mouse.up();
    await browserPane.waitFor({ state: "hidden" });
    assert.equal(await browserPane.isVisible(), false, "dragging the directory to its minimum collapses it");
    await page.getByRole("button", { name: "展开目录", exact: true }).click();
    const resetHandle = await handle.boundingBox();
    await page.mouse.move(resetHandle.x + resetHandle.width / 2, resetHandle.y + resetHandle.height / 2);
    await page.mouse.down(); await page.mouse.move(270, resetHandle.y + resetHandle.height / 2, { steps: 12 }); await page.mouse.up();
    await page.screenshot({ path: path.join(evidence, "jupyter-files.png") });
    await captureNarrowLayout("jupyter-files-820.png");
    for (const width of [839, 1101, 1440]) await captureNarrowLayout(`jupyter-files-${width}.png`, width);

    await editor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("browser draft kept on conflict\n");
    raceOnMetadata = true;
    await page.getByRole("button", { name: "保存", exact: true }).click();
    await page.locator(".jp-Dialog").waitFor();
    assert.equal(requestLog.filter(request => request.method === "PUT" && request.path.includes("notes.txt")).at(-1).body.base_sha256, savedHash);
    assert.equal(files.get("notes.txt"), "Agent changed after metadata GET\n");
    assert.match(await editor.innerText(), /browser draft kept on conflict/);
    await page.locator(".jp-Dialog button").last().click();
    await page.getByRole("button", { name: "查看磁盘差异" }).click();
    await page.locator(".wb-diff").waitFor();
    assert.match(await page.locator(".wb-diff textarea").nth(0).inputValue(), /browser draft kept/);
    assert.match(await page.locator(".wb-diff textarea").nth(1).inputValue(), /Agent changed/);
    await page.locator(".jp-Dialog button").last().click();

    // Switching projects and receiving SSE must preserve the original dirty buffer.
    projects[0].availability = "unavailable"; projects[0].error = "temporarily_disconnected";
    emit("projects.updated", {});
    await page.locator(".wb-project-availability").waitFor({ state: "visible" });
    assert.equal(await page.getByLabel("当前项目").inputValue(), projectId, "an unavailable active project remains selected");
    await page.getByLabel("当前项目").selectOption(secondProjectId);
    assert.equal(await page.getByLabel("当前项目").locator(`option[value="${projectId}"]`).count(), 1, "dirty unavailable workspace remains reachable in the menu");
    assert.match(await page.getByLabel("当前项目").locator(`option[value="${projectId}"]`).innerText(), /未保存/);
    const writesBeforeOfflineSwitch = requestLog.filter(request => request.method === "PUT").length;
    assert.equal(await page.getByLabel("当前项目").locator(`option[value="${projectId}"]`).isEnabled(), true, "an open offline draft can still be selected");
    await page.getByLabel("当前项目").selectOption(projectId);
    assert.equal(await page.getByLabel("当前项目").inputValue(), projectId, "switching to an offline workspace uses its existing browser draft");
    await page.locator(".wb-project-availability").waitFor({ state: "visible" });
    assert.match(await editor.innerText(), /browser draft kept on conflict/);
    assert.equal(requestLog.filter(request => request.method === "PUT").length, writesBeforeOfflineSwitch, "switching an offline draft never saves it");
    await page.getByLabel("当前项目").selectOption(secondProjectId);
    const omittedProject = projects.shift(); emit("projects.updated", {});
    await page.locator(`.wb-hub-unavailable-projects .wb-hub-project[data-project-id="${projectId}"]`).waitFor({ state: "detached" });
    await page.getByLabel("当前项目").selectOption(projectId);
    assert.equal(await page.getByLabel("当前项目").inputValue(), projectId, "an omitted catalog entry still opens its existing dirty workspace");
    assert.match(await editor.innerText(), /browser draft kept on conflict/);
    assert.equal(requestLog.filter(request => request.method === "PUT").length, writesBeforeOfflineSwitch);
    projects.unshift(omittedProject);
    delete projects[0].availability; delete projects[0].error; emit("projects.updated", {});
    await page.waitForFunction(id => !document.querySelector(`select[aria-label="当前项目"] option[value="${id}"]`)?.disabled, projectId);
    await page.getByLabel("当前项目").selectOption(projectId);
    assert.match(await editor.innerText(), /browser draft kept on conflict/);
    projects[1].availability = "unavailable"; projects[1].error = "directory_removed"; emit("projects.updated", {});
    await page.getByLabel("当前项目").locator(`option[value="${secondProjectId}"]`).waitFor({ state: "detached" });
    assert.equal(await page.locator(`.wb-hub-unavailable-projects .wb-hub-project[data-project-id="${secondProjectId}"]`).count(), 1, "an opened clean unavailable workspace leaves the menu but stays in catalog history");
    delete projects[1].availability; delete projects[1].error; emit("projects.updated", {});
    await page.getByLabel("当前项目").locator(`option[value="${secondProjectId}"]`).waitFor({ state: "attached" });
    hubOutage = true;
    await page.getByRole("button", { name: "全部项目 / 任务总览", exact: true }).click();
    await page.getByRole("button", { name: "刷新总览", exact: true }).click();
    await page.getByText(/读取未完成，保留上次总览/).waitFor();
    assert.equal(await page.locator(".wb-hub-task").count(), 3);
    hubOutage = false;
    hubAuthorityOutage = true;
    await page.getByRole("button", { name: "刷新总览", exact: true }).click();
    await page.locator(".wb-hub-status").filter({ hasText: "catalog_authority_unavailable" }).waitFor();
    assert.equal(await page.locator(".wb-hub-task").count(), 3, "HTTP 200 with catalog_errors preserves the last known tasks");
    assert.match(await page.locator(".wb-hub-status").innerText(), /postgresql/);
    assert.doesNotMatch(await page.locator(".wb-hub-errors").innerText(), /undefined/);
    const unavailableStartup = await context.newPage();
    unavailableStartup.on("pageerror", error => errors.push(error.stack));
    await unavailableStartup.goto(origin);
    await unavailableStartup.locator(".wb-hub-status").filter({ hasText: "catalog_authority_unavailable" }).waitFor();
    assert.match(await unavailableStartup.locator(".wb-hub-empty").innerText(), /尚不能确定项目或任务是否为空/);
    assert.doesNotMatch(await unavailableStartup.locator(".wb-hub").innerText(), /尚未发现项目/);
    await unavailableStartup.close();
    hubAuthorityOutage = false;
    await page.getByLabel("当前项目").selectOption(secondProjectId);
    await page.getByLabel("当前项目").selectOption(projectId);
    assert.match(await editor.innerText(), /browser draft kept on conflict/);
    emit("file.changed", { path: "notes.txt", hash: sha(files.get("notes.txt")) });
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("外部版本已变"));
    assert.match(await editor.innerText(), /browser draft kept on conflict/);

    await page.getByRole("button", { name: "重新读取", exact: true }).click();
    await page.locator(".jp-Dialog").getByRole("button", { name: "重新读取", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".cm-content")?.textContent.includes("Agent changed"));

    await editor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("snapshot being saved\n");
    delaySaveOnce = true;
    const saveRequest = page.waitForRequest(request => request.method() === "PUT" && request.url().includes("contents/notes.txt"));
    await page.getByRole("button", { name: "保存", exact: true }).click();
    await saveRequest;
    await editor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("typed while save was in flight\n");
    assert.equal(files.get("notes.txt"), "snapshot being saved\n");
    assert.ok(releaseSave); releaseSave(); releaseSave = null;
    await page.waitForResponse(response => response.request().method() === "GET" && response.url().includes("notes.txt?content=0"));
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("未保存"));
    assert.match(await editor.innerText(), /typed while save was in flight/);
    await page.getByRole("button", { name: "保存", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("已保存"));
    assert.equal(files.get("notes.txt"), "typed while save was in flight\n");

    // Native FileBrowser commands exercise the full drive adapter, rather
    // than calling a parallel hand-written file manager from the test.
    const listing = name => page.locator(".wb-workspace:not([hidden]) .jp-DirListing-item").filter({ hasText: name });
    async function fileCommand(name, command) {
      await listing(name).click({ button: "right" });
      await page.getByRole("menuitem", { name: command, exact: true }).click();
    }
    await fileCommand("notes.txt", "创建副本");
    await listing("notes.txt-Copy").waitFor();
    assert.equal(files.get("notes.txt-Copy"), files.get("notes.txt"));
    await fileCommand("notes.txt-Copy", "重命名");
    const rename = page.locator(".wb-workspace:not([hidden]) .jp-DirListing-editor");
    await rename.fill("notes-copy.txt"); await rename.press("Enter");
    await listing("notes-copy.txt").waitFor();
    assert.equal(files.has("notes.txt-Copy"), false);
    const downloadPromise = page.waitForEvent("download");
    await fileCommand("notes-copy.txt", "下载");
    const download = await downloadPromise;
    await download.saveAs(path.join(evidence, "downloaded-adapter-copy.txt"));
    assert.equal(fs.readFileSync(path.join(evidence, "downloaded-adapter-copy.txt"), "utf8"), files.get("notes.txt"));
    await fileCommand("notes-copy.txt", "删除");
    await page.locator(".jp-Dialog").getByRole("button", { name: "Delete", exact: true }).click();
    await listing("notes-copy.txt").waitFor({ state: "detached" });
    assert.equal(files.has("notes-copy.txt"), false);
    const [chooser] = await Promise.all([
      page.waitForEvent("filechooser"),
      page.locator(".wb-workspace:not([hidden]) .jp-id-upload").click()
    ]);
    await chooser.setFiles({ name: "uploaded.txt", mimeType: "text/plain", buffer: Buffer.from("upload adapter bytes\n") });
    await listing("uploaded.txt").waitFor();
    assert.equal(files.get("uploaded.txt"), "upload adapter bytes\n");

    await listing("notes.txt").dblclick();
    await page.getByRole("button", { name: "另存为", exact: true }).click();
    await page.locator(".jp-Dialog input").fill("notes-candidate.txt");
    await page.locator(".jp-Dialog button").last().click();
    await listing("notes-candidate.txt").waitFor();
    assert.equal(files.get("notes-candidate.txt"), files.get("notes.txt"));

    await listing("notes.txt").dblclick();
    await page.getByRole("button", { name: "记录检查点", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("检查点"));
    const checkpointId = [...checkpoints.values()].filter(cp => cp.path === "notes.txt").at(-1).id;
    const checkpointText = files.get("notes.txt");
    await editor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("later revision after checkpoint\n");
    await page.getByRole("button", { name: "保存", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("已保存"));
    await page.getByRole("button", { name: "恢复检查点", exact: true }).click();
    const choice = page.locator(".jp-Dialog select");
    await choice.waitFor();
    const options = await choice.locator("option").allTextContents();
    const checkpointLabel = options.find(option => option.startsWith(checkpointId + " · "));
    assert.ok(checkpointLabel, `the native checkpoint dialog must contain ${checkpointId}; got ${JSON.stringify(options)}`);
    await choice.selectOption({ label: checkpointLabel });
    await page.locator(".jp-Dialog button").last().click();
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("检查点已恢复"));
    assert.equal(files.get("notes.txt"), checkpointText);
    assert.match(await editor.innerText(), /later revision after checkpoint/);
    await page.getByRole("button", { name: "重新读取", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".cm-content")?.textContent.includes("typed while save was in flight"));

    await page.locator(".wb-workspace:not([hidden]) .jp-DirListing-item").filter({ hasText: "POSCAR" }).click();
    await page.locator(".wb-weas-stage canvas").first().waitFor();
    const structureView = page.locator(".wb-view-structure:not([hidden])");
    await structureView.getByText("晶胞、PBC 和结构来源", { exact: true }).click();
    await structureView.getByLabel("cell-1-1 (Å)", { exact: true }).fill("3.25");
    await page.getByRole("button", { name: "将晶胞/PBC应用到草稿" }).click();
    await page.waitForFunction(() => document.querySelector(".wb-view-structure:not([hidden]) .wb-input-status")?.textContent.includes("未保存结构"));
    const writesBeforeModeSwitch = requestLog.filter(request => request.method === "PUT").length;
    await fileRows("INCAR").click();
    await page.locator('.wb-workspace:not([hidden]) .wb-view-parameters:not([hidden])').waitFor({ state: "visible" });
    await page.locator('.wb-workspace:not([hidden]) .wb-view-parameters').getByLabel("ENCUT", { exact: true }).waitFor();
    assert.equal(await page.locator('.wb-workspace:not([hidden]) .wb-filebrowser').isVisible(), true, "the directory stays beside the parameter editor");
    await fileRows("POSCAR").click();
    await structureView.waitFor({ state: "visible" });
    assert.equal(await structureView.getByLabel("cell-1-1 (Å)", { exact: true }).inputValue(), "3.25");
    assert.match(await structureView.locator(".wb-input-status").innerText(), /未保存结构/);
    assert.equal(requestLog.filter(request => request.method === "PUT").length, writesBeforeModeSwitch, "switching from structure to parameters and back retains the geometry draft without writing");
    await page.getByRole("button", { name: "保存结构", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("结构已保存"));
    const savedStructure = requestLog.findLast(request => request.method === "PUT" && request.path.includes("/structures/"));
    assert.equal(savedStructure.body.geometry.cell[0][0], 3.25);
    assert.deepEqual(savedStructure.body.geometry.site_ids, ["site:0", "site:1"]);
    await page.screenshot({ path: path.join(evidence, "weas-editor.png") });
    await structureView.locator(".wb-weas-stage").focus(); await page.keyboard.press("ControlOrMeta+z");
    await page.waitForFunction(() => document.querySelector(".wb-view-structure:not([hidden]) .wb-input-status")?.textContent.includes("未保存结构"));
    await page.getByRole("button", { name: "保存结构", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-view-structure:not([hidden]) .wb-input-status")?.textContent.includes("已保存"));
    assert.ok(requestLog.findLast(request => request.method === "PUT" && request.path.includes("/structures/")).body.geometry.site_ids.every(id => id.startsWith("saved-site:")));
    await structureView.locator(".wb-weas-stage").focus(); await page.keyboard.press("ControlOrMeta+y");
    await page.waitForFunction(() => document.querySelector(".wb-view-structure:not([hidden]) .wb-input-status")?.textContent.includes("未保存结构"));
    await page.getByRole("button", { name: "保存结构", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-view-structure:not([hidden]) .wb-input-status")?.textContent.includes("已保存"));
    assert.equal(geometry.cell[0][0], 3.25);

    async function beginChooseParameterFile(filename = "INCAR", waitForRead = true) {
      if (!await page.getByRole("button", { name: "参数", exact: true }).isVisible()) await page.getByRole("button", { name: "项目文件", exact: true }).click();
      await page.getByRole("button", { name: "参数", exact: true }).click();
      await page.getByRole("button", { name: "选择参数文件", exact: true }).click();
      const dialog = page.locator(".jp-Dialog");
      await dialog.locator(".jp-DirListing-item").filter({ hasText: filename }).click();
      const loaded = waitForRead ? page.waitForResponse(response => response.request().method() === "GET" && response.url().includes(`/parameters/${encodeURIComponent(filename)}`)) : null;
      await dialog.locator(".jp-Dialog-button.jp-mod-accept").click();
      // Keep the response promise in an object.  A dirty parameter switch
      // opens a second confirmation dialog before the target GET is sent, so
      // awaiting the response here would deadlock the browser test.
      return { loaded };
    }
    async function chooseParameters() {
      const attempt = await beginChooseParameterFile("INCAR");
      await attempt.loaded;
    }
    const writesBeforeParameterSelection = requestLog.filter(request => request.method === "PUT").length;
    await chooseParameters();
    await page.locator(".wb-workspace:not([hidden])").getByLabel("ENCUT", { exact: true }).waitFor();
    assert.equal(requestLog.filter(request => request.method === "PUT").length, writesBeforeParameterSelection, "choosing parameters only reads the selected file");
    await page.locator(".wb-workspace:not([hidden])").getByLabel("ENCUT", { exact: true }).fill("450");
    await page.getByRole("button", { name: "保存字段修改", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("参数已保存"));
    assert.match(files.get("INCAR"), /CUSTOM_UNKNOWN = keep-me/);
    assert.match(files.get("INCAR"), /# preserve comment/);

    // Scientific panes must refresh a clean same-path source after an explicit
    // raw-text save. Reusing its old DTO here would show ENCUT=450 even though
    // the real project file already contains the new revision.
    await page.locator('.wb-workspace:not([hidden]) .wb-workspace-modes').getByRole("button", { name: "原文", exact: true }).click();
    await page.waitForFunction(() => [...document.querySelectorAll('.wb-workspace:not([hidden]) .cm-content')].some(editor => editor.getClientRects().length && editor.textContent.includes("CUSTOM_UNKNOWN")));
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("INCAR") && document.querySelector(".wb-file-status")?.title.includes("SHA-256"));
    const rawIncar = page.locator('.wb-workspace:not([hidden]) .cm-content:visible');
    await rawIncar.click();
    await page.keyboard.press("ControlOrMeta+A");
    await page.keyboard.insertText(files.get("INCAR").replace(/ENCUT\s*=\s*\S+/, "ENCUT = 455"));
    const rawParameterSaved = page.waitForResponse(response => response.request().method() === "PUT" && response.url().includes("/contents/INCAR"));
    await fileToolbar.getByRole("button", { name: "保存", exact: true }).click();
    await rawParameterSaved;
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("已保存"));
    assert.match(files.get("INCAR"), /ENCUT = 455/);
    const cleanParameterReload = page.waitForResponse(response => response.request().method() === "GET" && response.url().includes("/parameters/INCAR"));
    await page.locator('.wb-workspace:not([hidden]) .wb-workspace-modes').getByRole("button", { name: "参数", exact: true }).click();
    await cleanParameterReload;
    await page.waitForFunction(() => document.querySelector('.wb-workspace:not([hidden]) .wb-view-parameters:not([hidden]) input[aria-label="ENCUT"]')?.value === "455");
    assert.equal(await page.locator('.wb-workspace:not([hidden]) .wb-filebrowser').isVisible(), true, "the same directory remains visible after raw/scientific revision synchronization");
    assert.match(files.get("INCAR"), /CUSTOM_UNKNOWN = keep-me/);

    // A failed switch must keep the old source, the dirty browser draft and
    // its engine selector.  A later successful save must also clear the old
    // read-error status before the next switch is attempted.
    const parameterRegressionView = page.locator('.wb-workspace:not([hidden]) .wb-view-parameters:not([hidden])');
    const parameterRegressionStatus = parameterRegressionView.locator('.wb-input-status');
    await parameterRegressionView.getByLabel("ENCUT", { exact: true }).fill("460");
    // Change the selector temporarily so the failed read proves that open()
    // restores the source engine rather than merely leaving the current UI
    // value unchanged.  The source itself remains a VASP INCAR.
    await parameterRegressionView.getByLabel("参数引擎", { exact: true }).selectOption("gromacs");
    parameterOutage = true;
    const failedSwitch = await beginChooseParameterFile("retry.in");
    const failedDialog = page.locator(".jp-Dialog").filter({ hasText: "读取失败时仍保留原草稿" });
    await failedDialog.waitFor();
    assert.match(await failedDialog.innerText(), /切换成功后会丢弃这份草稿/);
    await failedDialog.getByRole("button", { name: "丢弃草稿并读取", exact: true }).click();
    await failedSwitch.loaded;
    await page.waitForFunction(() => document.querySelector('.wb-view-parameters:not([hidden]) .wb-input-status')?.textContent.includes("retry.in 读取失败"));
    assert.equal(await parameterRegressionView.getByLabel("ENCUT", { exact: true }).inputValue(), "460");
    assert.match(await parameterRegressionStatus.innerText(), /retry\.in 读取失败/);
    assert.match(await parameterRegressionStatus.innerText(), /仍保留 INCAR 及其草稿/);
    assert.equal(await parameterRegressionView.getByLabel("参数引擎", { exact: true }).inputValue(), "vasp");

    parameterOutage = false;
    const saveOldSource = page.waitForResponse(response => response.request().method() === "PUT" && response.url().includes("/parameters/INCAR"));
    await parameterRegressionView.getByRole("button", { name: "保存字段修改", exact: true }).click();
    await saveOldSource;
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("参数已保存"));
    assert.match(files.get("INCAR"), /ENCUT = 460/);
    assert.doesNotMatch(await parameterRegressionStatus.innerText(), /读取失败/);

    // A clean successful switch loads the new source.  If that source is then
    // edited, cancelling a second switch keeps its draft; confirming the
    // switch discards it and loads the selected target.
    const retryLoaded = await beginChooseParameterFile("retry.in");
    await retryLoaded.loaded;
    await page.waitForFunction(() => document.querySelector('.wb-view-parameters:not([hidden]) .wb-input-status')?.textContent.includes("retry.in"));
    assert.equal(await parameterRegressionView.getByLabel("ENCUT", { exact: true }).inputValue(), "300");
    await parameterRegressionView.getByLabel("ENCUT", { exact: true }).fill("350");
    const targetGetsBeforeCancel = requestLog.filter(request => request.method === "GET" && request.path.includes("/parameters/INCAR")).length;
    await beginChooseParameterFile("INCAR", false);
    const cancelDialog = page.locator(".jp-Dialog").last();
    await cancelDialog.waitFor();
    assert.match(await cancelDialog.innerText(), /未保存草稿/);
    await cancelDialog.locator(".jp-Dialog-button.jp-mod-reject").click();
    await cancelDialog.waitFor({ state: "detached" });
    await page.waitForTimeout(25);
    assert.equal(requestLog.filter(request => request.method === "GET" && request.path.includes("/parameters/INCAR")).length, targetGetsBeforeCancel);
    assert.equal(await parameterRegressionView.getByLabel("ENCUT", { exact: true }).inputValue(), "350");
    assert.match(await parameterRegressionStatus.innerText(), /retry\.in/);

    // Selecting another file must detect its engine rather than reuse a
    // previous GROMACS choice for this VASP INCAR.
    await parameterRegressionView.getByLabel("参数引擎", { exact: true }).selectOption("gromacs");
    const confirmedSwitch = await beginChooseParameterFile("INCAR");
    const confirmDialog = page.locator(".jp-Dialog").last();
    await confirmDialog.waitFor();
    assert.match(await confirmDialog.innerText(), /未保存草稿/);
    await confirmDialog.getByRole("button", { name: "丢弃草稿并读取", exact: true }).click();
    const switchedResponse = await confirmedSwitch.loaded;
    assert.equal(switchedResponse.status(), 200, "a previous engine selection cannot reject a valid INCAR");
    assert.equal(new URL(switchedResponse.url()).searchParams.has("engine"), false, "file selection delegates engine detection to the scientific registry");
    await page.waitForFunction(() => document.querySelector('.wb-view-parameters:not([hidden]) .wb-input-status')?.textContent.includes("INCAR"));
    assert.equal(await parameterRegressionView.getByLabel("ENCUT", { exact: true }).inputValue(), "460");
    assert.equal(await parameterRegressionView.getByLabel("参数引擎", { exact: true }).inputValue(), "vasp");

    await page.getByRole("button", { name: "检查 · 提交 · 跟踪", exact: true }).click();
    await page.locator(".wb-task-list button").first().click();
    const taskDetails = page.locator(".wb-workspace:not([hidden]) .wb-task-body");
    const detailFields = await taskDetails.locator("dl").allInnerTexts();
    const detailsText = detailFields.join("\n");
    assert.match(detailsText, /未提供/);
    assert.match(detailsText, /运行中/);
    assert.match(detailsText, /CPU 8/);
    assert.match(detailsText, /最多任务数 8/);
    assert.match(detailsText, /09:08/);
    assert.doesNotMatch(detailsText, /prepared|RUNNING|not_evaluated|Not provided|max_ntasks|whole_node|\"partition\"|\"cpus\"|2026-11-25T14:08|\.538640/);
    await page.getByRole("button", { name: "查询状态", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-operation:not([hidden])")?.textContent.includes('"completed"'));
    // One focused recovery-source scenario: native selection, cancellation and
    // an explicitly supplied advanced mode all bind the selected parent task.
    const recoveryRequests = () => requestLog.filter(request => request.method === "POST" && request.path.endsWith("/ui-fixture/recover"));
    const recoveryButton = page.getByRole("button", { name: "恢复 / 下一轮", exact: true });
    const recoveryCases = [];
    for (const [label, mode] of [["本次原始输入", "original"], ["已回收的最终结构", "final_geometry"]]) {
      await recoveryButton.click();
      const dialog = page.locator(".jp-Dialog"); await dialog.locator("select").waitFor();
      assert.deepEqual(await dialog.locator("option").allTextContents(), ["本次原始输入", "已回收的最终结构"]);
      assert.match(await dialog.innerText(), /父输入和产物保持原样/);
      await dialog.locator("select").selectOption({ label });
      if (mode === "final_geometry") await dialog.screenshot({ path: path.join(evidence, "recovery-source-dialog.png") });
      const accepted = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith("/ui-fixture/recover"));
      await dialog.getByRole("button", { name: "创建新运行", exact: true }).click();
      await accepted;
      assert.equal(recoveryRequests().at(-1).body.arguments.recovery_mode, mode);
      recoveryCases.push({ selection: label, recovery_mode: mode });
    }
    const beforeCancel = recoveryRequests().length;
    await recoveryButton.click();
    await page.locator(".jp-Dialog").getByRole("button", { name: "取消", exact: true }).click();
    await page.locator(".jp-Dialog").waitFor({ state: "detached" });
    assert.equal(recoveryRequests().length, beforeCancel);
    await page.locator(".wb-workspace:not([hidden])").getByText("操作参数与现有配置", { exact: true }).click();
    await page.locator(".wb-workspace:not([hidden])").getByLabel("任务操作参数 JSON").fill('{"recovery_mode":"original","new_task_id":"explicit-next-run"}');
    const explicitRecovery = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith("/ui-fixture/recover"));
    await recoveryButton.click(); await explicitRecovery;
    assert.equal(await page.locator(".jp-Dialog").count(), 0);
    assert.deepEqual(recoveryRequests().at(-1).body.arguments, { recovery_mode: "original", new_task_id: "explicit-next-run" });
    fs.writeFileSync(path.join(evidence, "recovery-selection.json"), JSON.stringify({ status: "passed", parent_task_id: "ui-fixture", selections: recoveryCases, cancel_posted: false, advanced_arguments_preserved: true }, null, 2));
    await page.getByRole("button", { name: "结果与历史", exact: true }).click();
    await page.frameLocator(".wb-results").locator("#workspace-title").waitFor();
    await page.screenshot({ path: path.join(evidence, "results-pane.png") });
    // Sealed input metadata must reach the real parameter and text editors.
    // Keep this last so writable fixtures still exercise save/conflict/drafts.
    filesWritable = false;
    const writesBeforeSealedRead = requestLog.filter(request => request.method === "PUT").length;
    const sealedParameters = files.get("INCAR");
    await chooseParameters();
    const parameterView = page.locator('.wb-workspace:not([hidden]) .wb-view-parameters:not([hidden])');
    await page.waitForFunction(() => document.querySelector('.wb-view-parameters:not([hidden]) .wb-input-status')?.textContent.includes("已封存"));
    assert.equal(await parameterView.getByLabel("ENCUT", { exact: true }).isDisabled(), true);
    assert.equal(await parameterView.getByLabel("参数文件原文", { exact: true }).evaluate(input => input.readOnly), true);
    for (const name of ["保存字段修改", "保存原文"]) assert.equal(await parameterView.getByRole("button", { name, exact: true }).isDisabled(), true);
    await page.screenshot({ path: path.join(evidence, "sealed-parameters.png") });
    assert.equal(files.get("INCAR"), sealedParameters);
    await page.getByRole("button", { name: "项目文件", exact: true }).click();
    await fileRows("uploaded.txt").dblclick();
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("只读"));
    for (const name of ["保存", "记录检查点", "恢复检查点"]) assert.equal(await fileToolbar.getByRole("button", { name, exact: true }).isDisabled(), true, `${name} cannot mutate a sealed document`);
    const sealedEditor = page.locator(".cm-content:visible");
    const sealedText = await sealedEditor.innerText();
    await sealedEditor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("must not edit a sealed input\n");
    assert.equal(await sealedEditor.innerText(), sealedText, "the native file editor rejects edits to a sealed input");
    assert.equal(files.get("uploaded.txt"), "upload adapter bytes\n");
    assert.equal(requestLog.filter(request => request.method === "PUT").length, writesBeforeSealedRead, "read-only parameter/text interactions never send PUT");
    const forbidden = networks.filter(url => /\/api\/(sessions|kernels|kernelspecs|terminals)|\/api\/translations|cdn\./.test(url));
    assert.deepEqual(forbidden, []);
    assert.equal(errors.length, 0, errors.slice(0, 3).join("\n\n"));
    const manifest = JSON.parse(fs.readFileSync(path.join(root, "workbench-assets", "asset-manifest.json")));
    for (const filename of manifest.files) assert.equal(sha(fs.readFileSync(path.join(root, filename))), manifest.sha256[filename], filename);
    const summary = { stage: "0", scope: "mock UI adapter integration only; no scientific or remote execution claim", assertions: ["default project hub groups identical task IDs by project", "task cards and details show concise Chinese states, local short times and readable resources without protocol keys", "recorded scheduler filters retain source and elapsed meaning", "prepared task without a job/sample has no expired-observation alert", "HTTP outage preserves hub cards and dirty editor", "HTTP 200 authority errors preserve prior catalog/tasks and first startup is not empty success", "real upstream Jupyter FileBrowser/FileEditor mounted", "file toolbar disables document actions without an editor and structure/parameter actions on directories", "explicit save writes canonical API", "GET-to-PUT race preserves original document base SHA-256 and dirty buffer", "typing while HTTP save is pending remains dirty after receipt", "SSE/project switch preserve dirty buffers", "disk/buffer comparison", "native duplicate/rename/download/delete/upload/SaveAs commands", "checkpoint create/restore keeps browser buffer until explicit reload", "native WEAS UI mounted; cell edit/save/undo/redo across repeated source hashes and site aliases", "parameter picker loads without writing and unknown text survives explicit save", "sealed parameter/text inputs are read-only with save/checkpoint actions disabled and no PUT", "task operation handle/result pane loaded", "recover selects original or collected final geometry; cancel and advanced mode preserved", "all runtime requests same-origin; no kernel/session/translation/CDN", "all static asset hashes verified"], request_count: networks.length, asset_count: manifest.files.length, bytes: manifest.files.reduce((sum, file) => sum + fs.statSync(path.join(root, file)).size, 0), forbidden_requests: forbidden, errors };
    fs.writeFileSync(path.join(evidence, "integration-result.json"), JSON.stringify(summary, null, 2));
    fs.writeFileSync(path.join(evidence, "network-requests.json"), JSON.stringify(networks, null, 2));
    fs.writeFileSync(path.join(evidence, "api-requests.json"), JSON.stringify(requestLog, null, 2));
    console.log(JSON.stringify({ ...summary, evidence }, null, 2));
  } catch (error) {
    await page.screenshot({ path: path.join(evidence, "failure.png") }).catch(() => {});
    fs.writeFileSync(path.join(evidence, "failure.json"), JSON.stringify({ error: error.stack, errors, networks, requests: requestLog }, null, 2));
    throw error;
  } finally { await context.close(); await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; }).finally(() => { for (const response of sse) response.end(); server.closeAllConnections(); server.close(); });
