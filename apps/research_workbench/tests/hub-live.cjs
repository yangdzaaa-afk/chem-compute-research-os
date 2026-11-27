"use strict";
// Real resident page + ordinary production actors. Every directory and task is
// isolated under the supplied external evidence tree; no remote execution.
const fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict"), { promisify } = require("node:util"), { execFile } = require("node:child_process");
const { chromium } = require("@playwright/test");
const origin = process.env.CHEM_COMPUTE_HUB_URL?.replace(/\/$/, ""), evidence = process.env.CHEM_COMPUTE_HUB_EVIDENCE;
const runtime = process.env.CHEM_COMPUTE_HUB_RUNTIME || path.resolve(__dirname, "../../.."), actor = process.env.CHEM_COMPUTE_HUB_ACTOR;
if (!origin || !evidence || !actor || !["127.0.0.1", "localhost"].includes(new URL(origin).hostname) || !path.isAbsolute(evidence)) throw new Error("Set loopback CHEM_COMPUTE_HUB_URL, absolute external CHEM_COMPUTE_HUB_EVIDENCE, and ordinary CHEM_COMPUTE_HUB_ACTOR.");
const stamp = `${Date.now()}-${process.pid}`, integration = path.join(evidence, "integration"), output = path.join(evidence, "frontend", stamp), fixtures = path.join(integration, `ui-${stamp}`), stateRoot = path.join(integration, "evidence");
fs.mkdirSync(output, { recursive: true });
const projectA = path.join(fixtures, "agent-a", "project"), projectB = path.join(fixtures, "agent-b", "project"), manual = path.join(fixtures, "manual-project"), missing = path.join(fixtures, "temporarily-unavailable");
for (const root of [projectA, projectB, manual, missing]) fs.mkdirSync(root, { recursive: true });
const water = "%chk=water.chk\n%mem=1GB\n%nprocshared=1\n#p HF/STO-3G SP\n\nResident hub fixture\n\n0 1\nO 0.0 0.0 0.0\nH 0.7586 0.0 0.5043\nH -0.7586 0.0 0.5043\n\n";
fs.writeFileSync(path.join(projectA, "water.gjf"), water); fs.writeFileSync(path.join(projectB, "water.gjf"), water.replace("Resident hub fixture", "Independent agent B"));
fs.writeFileSync(path.join(projectA, "notes.txt"), "agent A disk version\n"); fs.writeFileSync(path.join(manual, "README.md"), "web-added local directory\n");
const network = [], errors = [], writes = [], actors = [], httpErrors = [];
async function api(resource, method = "GET", body) { const response = await fetch(`${origin}/api/${resource}`, { method, headers: body === undefined ? undefined : { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) }); const data = await response.json(); assert.ok(response.ok, `${method} ${resource}: ${JSON.stringify(data)}`); return data; }
async function prepare(root) {
  const env = { ...process.env, CHEM_COMPUTE_EVIDENCE_ROOT: stateRoot }; delete env.CHEM_COMPUTE_TASK_AUTHORITY_DSN;
  const result = await promisify(execFile)(process.env.CHEM_COMPUTE_TEST_PYTHON || "/Users/yangz/Python/environments/main-py312/bin/python", [actor, "--runtime", runtime, "--project", root, "--evidence", stateRoot, "--task", "same-task"], { env, timeout: 60000 });
  const data = JSON.parse(result.stdout); assert.equal(data.status, "prepared"); assert.deepEqual(data.jobs, []); actors.push(data); fs.writeFileSync(path.join(output, `actor-${actors.length}.json`), JSON.stringify(data, null, 2));
}
(async () => {
  const initial = await api("projects"); if (process.env.CHEM_COMPUTE_HUB_EXPECT_EMPTY) assert.equal(initial.projects.length, 0);
  const browser = await chromium.launch({ executablePath: process.env.CHEM_COMPUTE_BROWSER || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
  page.on("pageerror", error => errors.push(error.stack)); page.on("request", request => { network.push(request.url()); if (request.method() !== "GET") writes.push({ method: request.method(), url: request.url(), body: request.postDataJSON() }); });
  page.on("response", response => { if (response.status() >= 400) httpErrors.push({ url: response.url(), status: response.status() }); });
  await page.route("**/*", route => route.request().url().startsWith(origin + "/") || route.request().url().startsWith("data:") ? route.continue() : route.abort());
  try {
    await page.goto(origin); await page.locator(".wb-hub").waitFor({ state: "visible" }); assert.match(await page.locator(".wb-hub h1").innerText(), /全部项目/);
    if (process.env.CHEM_COMPUTE_HUB_EXPECT_EMPTY) { await page.getByText(/尚未发现项目。添加本机已有目录/).waitFor(); await page.screenshot({ path: path.join(output, "empty-start.png") }); }
    const startedA = Date.now(); await prepare(projectA);
    await page.locator(".wb-hub-project").filter({ has: page.locator(".wb-hub-root", { hasText: projectA }) }).waitFor({ timeout: 15000 });
    const observedA = Date.now() - startedA;
    const catalogA = await api("projects"), a = catalogA.projects.find(project => project.root === projectA); assert.ok(a);
    await page.getByLabel("当前项目", { exact: true }).selectOption(a.id);
    await page.locator(".wb-workspace:not([hidden]) .jp-DirListing-item").filter({ hasText: "notes.txt" }).dblclick();
    const editor = page.locator(".cm-content:visible"); await editor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("unsaved agent A browser draft\n");
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("未保存"));
    const openedEditor = await editor.elementHandle(), draftText = await editor.innerText(); assert.match(draftText, /^unsaved agent A browser draft/);
    const startedB = Date.now(); await prepare(projectB);
    await page.waitForFunction(root => Array.from(document.querySelectorAll('select[aria-label="当前项目"] option')).some(option => option.title === root), projectB, { timeout: 15000 });
    const observedB = Date.now() - startedB;
    assert.equal(await page.getByLabel("当前项目", { exact: true }).inputValue(), a.id); assert.equal(await editor.innerText(), draftText);
    assert.equal(await editor.evaluate((node, old) => node === old, openedEditor), true); assert.equal(fs.readFileSync(path.join(projectA, "notes.txt"), "utf8"), "agent A disk version\n");
    const catalogB = await api("projects"), b = catalogB.projects.find(project => project.root === projectB); assert.ok(b); assert.notEqual(a.id, b.id);
    const options = await page.getByLabel("当前项目", { exact: true }).locator("option").allTextContents(); assert.ok(options.some(label => label.includes(projectA.replace(/\/project$/, ""))) && options.some(label => label.includes(projectB.replace(/\/project$/, ""))));
    await page.getByRole("button", { name: "全部项目 / 任务总览", exact: true }).click();
    const aTask = page.locator(`.wb-hub-task[data-project-id="${a.id}"][data-task-id="same-task"]`), bTask = page.locator(`.wb-hub-task[data-project-id="${b.id}"][data-task-id="same-task"]`);
    await aTask.waitFor(); await bTask.waitFor(); assert.match(await aTask.innerText(), /已准备/); assert.match(await bTask.innerText(), /已准备/);
    assert.doesNotMatch(await aTask.innerText(), /\bprepared\b|Not provided/); assert.doesNotMatch(await bTask.innerText(), /\bprepared\b|Not provided/);
    assert.match(await aTask.innerText(), /尚未提交 \/ 尚无调度器采样/); assert.equal(await aTask.locator(".wb-hub-attention").count(), 0);
    await aTask.locator(".wb-hub-task-open").click(); await page.locator('.wb-workspace:not([hidden]) .wb-task-list button[data-task-id="same-task"][aria-pressed="true"]').waitFor(); assert.equal(await page.getByLabel("当前项目", { exact: true }).inputValue(), a.id);
    await page.getByRole("button", { name: "全部项目 / 任务总览", exact: true }).click(); await bTask.locator(".wb-hub-task-open").click(); await page.locator('.wb-workspace:not([hidden]) .wb-task-list button[data-task-id="same-task"][aria-pressed="true"]').waitFor(); assert.equal(await page.getByLabel("当前项目", { exact: true }).inputValue(), b.id);
    await page.getByLabel("当前项目", { exact: true }).selectOption(a.id); await page.getByRole("button", { name: "项目文件", exact: true }).click(); assert.equal(await page.locator(".cm-content:visible").innerText(), draftText);
    await page.getByRole("button", { name: "全部项目 / 任务总览", exact: true }).click(); await page.getByRole("button", { name: "添加本地项目", exact: true }).click(); await page.getByLabel("添加项目绝对路径", { exact: true }).fill(manual); await page.getByRole("button", { name: "添加目录", exact: true }).click();
    await page.locator(".wb-hub-project").filter({ has: page.locator(".wb-hub-root", { hasText: manual }) }).waitFor();
    await page.getByLabel("添加项目绝对路径", { exact: true }).fill(missing); await page.getByRole("button", { name: "添加目录", exact: true }).click(); await page.locator(".wb-hub-project").filter({ has: page.locator(".wb-hub-root", { hasText: missing }) }).waitFor();
    fs.renameSync(missing, missing + "-moved"); await page.getByRole("button", { name: "刷新总览", exact: true }).click();
    await page.waitForFunction(root => Array.from(document.querySelectorAll(".wb-hub-project")).some(card => card.getAttribute("data-project-root") === root && card.textContent.includes("目录不可用")), missing, { timeout: 15000 });
    assert.equal(await page.locator('.wb-hub-unavailable-projects').getAttribute("open"), null); await page.locator('.wb-hub-unavailable-projects > summary').click();
    assert.equal(await page.locator('.wb-hub-project').filter({ has: page.locator(".wb-hub-root", { hasText: missing }) }).locator(".wb-hub-project-open").isDisabled(), true);
    await page.screenshot({ path: path.join(output, "resident-projects-and-tasks.png") });
    const overview = await api("tasks"); assert.equal(overview.tasks.filter(task => task.task_id === "same-task" && [a.id, b.id].includes(task.project_id)).length, 2);
    assert.equal(writes.filter(request => /\/(submit|cancel|probe)(?:\?|$)/.test(request.url)).length, 0); assert.deepEqual(errors, []); assert.deepEqual(httpErrors, []); assert.equal(network.filter(url => !url.startsWith(origin + "/") && !url.startsWith("data:")).length, 0);
    const result = { status: "passed", origin, runtime, project_roots: { a: projectA, b: projectB, manual, unavailable: missing }, project_ids: { a: a.id, b: b.id }, actors, initial_project_count: initial.projects.length, observed_a_after_ms: observedA, observed_b_after_ms: observedB, checks: ["empty resident startup when requested", "independent ordinary agent processes discovered without restart", "same task id in distinct root/project identity", "full parent paths distinguish same-named projects", "automatic discovery preserves active project and exact dirty editor", "task overview navigation selects the correct project/task", "dirty buffer survives project switching", "web adds local project directory", "unavailable directory remains visible in folded history with reason", "all overview data from ordinary API; no remote execution"], network_count: network.length, writes, errors, http_errors: httpErrors };
    fs.writeFileSync(path.join(output, "hub-live-result.json"), JSON.stringify(result, null, 2)); console.log(JSON.stringify({ ...result, actors: actors.map(item => ({ ...item, input_identity: "recorded in evidence" })), output }, null, 2));
  } catch (error) { await page.screenshot({ path: path.join(output, "failure.png") }).catch(() => {}); fs.writeFileSync(path.join(output, "failure.json"), JSON.stringify({ error: error.stack, errors, network, writes, actors, http_errors: httpErrors }, null, 2)); throw error; }
  finally { page.removeAllListeners("dialog"); await page.close({ runBeforeUnload: false }); await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
