"use strict";
// Opt-in production loopback UI test, limited to an explicitly supplied
// evidence-root fixture project. It never submits or probes a remote cluster.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { chromium } = require("@playwright/test");

const origin = process.env.CHEM_COMPUTE_LIVE_URL;
const evidence = process.env.CHEM_COMPUTE_FRONTEND_EVIDENCE;
const projectRoot = process.env.CHEM_COMPUTE_LIVE_PROJECT_ROOT;
if (!origin || !evidence || !projectRoot || !new URL(origin).hostname.match(/^(127\.0\.0\.1|localhost)$/)) throw new Error("Explicit loopback URL, evidence directory and isolated fixture project root are required.");
if (!fs.realpathSync(projectRoot).startsWith(fs.realpathSync(evidence).split("/frontend-")[0] + "/")) throw new Error("Live fixture must be inside the same explicitly selected evidence tree.");
fs.mkdirSync(evidence, { recursive: true });
const sha = value => crypto.createHash("sha256").update(value).digest("hex");
const network = [], errors = [], responses = [], requests = [];

async function main() {
  const executable = process.env.CHEM_COMPUTE_BROWSER || (fs.existsSync(chromium.executablePath()) ? chromium.executablePath() : "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");
  const browser = await chromium.launch({ executablePath: executable, headless: true, args: ["--enable-unsafe-swiftshader"] });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  page.on("pageerror", error => errors.push(error.stack));
  page.on("console", async message => { if (message.type() === "error") { const args = await Promise.all(message.args().map(arg => arg.evaluate(value => value instanceof Error ? value.stack : String(value)).catch(() => ""))); errors.push(args.join(" ") || message.text()); } });
  page.on("response", response => { if (response.status() >= 400) responses.push({ url: response.url(), status: response.status() }); });
  page.on("request", request => { if (request.method() !== "GET") requests.push({ method: request.method(), url: request.url(), body: request.postData() }); });
  await page.route("**/*", route => { const url = route.request().url(); network.push(url); if (!url.startsWith(new URL(origin).origin + "/") && !url.startsWith("data:")) return route.abort(); return route.continue(); });
  try {
    const project = (await (await fetch(origin + "/api/projects")).json()).projects.find(project => project.root === projectRoot);
    assert.ok(project, "the service must explicitly register this fixture root");
    const api = `${origin}/api/projects/${project.id}`;
    const initialStructure = await (await fetch(api + "/structures/water.gjf")).json();
    const before = fs.readFileSync(path.join(projectRoot, "README.md"), "utf8");
    const text = before + "\nProduction UI explicit save verified.\n";
    await page.goto(`${origin}/?project=${encodeURIComponent(project.id)}`);
    await page.locator(".jp-DirListing-item").filter({ hasText: "README.md" }).dblclick();
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.title.includes("SHA-256"));
    const editor = page.locator(".cm-content"); await editor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText(text);
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("未保存"));
    assert.equal(fs.readFileSync(path.join(projectRoot, "README.md"), "utf8"), before);
    await page.getByRole("button", { name: "保存", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("已保存 README.md"));
    assert.equal(fs.readFileSync(path.join(projectRoot, "README.md"), "utf8"), text);
    const contents = await (await fetch(api + "/contents/README.md")).json();
    assert.equal(contents.hash, sha(Buffer.from(text)));
    await page.screenshot({ path: path.join(evidence, "production-files.png") });

    await page.locator(".jp-DirListing-item").filter({ hasText: "water.gjf" }).click();
    await page.getByRole("button", { name: "打开结构", exact: true }).click();
    const stage = page.locator(".wb-weas-stage"); await stage.locator("canvas").first().waitFor();
    const unchanged = fs.readFileSync(path.join(projectRoot, "water.gjf"));
    await stage.focus(); await page.keyboard.press("1");
    assert.equal(fs.readFileSync(path.join(projectRoot, "water.gjf")).toString(), unchanged.toString());
    async function operation(search, label) {
      await stage.focus(); await page.keyboard.press("Control+f");
      await stage.locator("#search-box").fill(search);
      await stage.locator("#search-results li").filter({ hasText: label }).first().click();
    }
    await operation("Select all", "Select: Select all");
    await operation("Translate", "Edit: Translate");
    const x = stage.locator(".dg .cr.number").filter({ has: page.locator(".property-name").filter({ hasText: /^x$/ }) }).locator("input").last();
    await x.fill("0.1"); await x.dispatchEvent("change"); await x.press("Enter");
    await page.waitForFunction(() => document.querySelector(".wb-view-structure .wb-input-status")?.textContent.includes("未保存结构"));
    assert.equal(fs.readFileSync(path.join(projectRoot, "water.gjf")).toString(), unchanged.toString());
    await page.getByRole("button", { name: "保存结构", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("结构已保存"));
    const moved = await (await fetch(api + "/structures/water.gjf")).json();
    assert.deepEqual(moved.symbols, initialStructure.symbols);
    moved.positions.forEach((position, index) => {
      assert.ok(Math.abs(position[0] - initialStructure.positions[index][0] - 0.1) < 1e-9);
      assert.ok(Math.abs(position[1] - initialStructure.positions[index][1]) < 1e-9);
      assert.ok(Math.abs(position[2] - initialStructure.positions[index][2]) < 1e-9);
    });
    assert.equal(moved.source_sha256, sha(fs.readFileSync(path.join(projectRoot, "water.gjf"))));
    assert.match(fs.readFileSync(path.join(projectRoot, "water.gjf"), "utf8"), /#p HF\/STO-3G SP/);
    await page.screenshot({ path: path.join(evidence, "production-weas.png") });

    await page.getByRole("button", { name: "项目文件", exact: true }).click();
    await page.locator(".jp-DirListing-item").filter({ hasText: "water.gjf" }).click();
    await page.getByRole("button", { name: "打开参数", exact: true }).click();
    const memory = (await page.getByLabel("%mem", { exact: true }).inputValue()) === "2GB" ? "1GB" : "2GB";
    await page.getByLabel("%mem", { exact: true }).fill(memory);
    await page.getByRole("button", { name: "保存字段修改", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-message")?.textContent.includes("参数已保存"));
    assert.ok(fs.readFileSync(path.join(projectRoot, "water.gjf"), "utf8").includes(`%mem=${memory}`));
    await page.screenshot({ path: path.join(evidence, "production-parameters.png") });

    await page.getByRole("button", { name: "检查 · 提交 · 跟踪", exact: true }).click();
    await page.getByText("从项目输入创建任务", { exact: true }).click();
    await page.getByLabel("新任务引擎").selectOption("gaussian");
    await page.getByLabel("任务输入相对路径").fill("water.gjf");
    await page.getByRole("button", { name: "检查并准备任务", exact: true }).click();
    await page.waitForFunction(() => document.querySelector(".wb-operation:not([hidden])")?.textContent.includes('"completed"'));
    const op = JSON.parse(await page.locator(".wb-operation").innerText());
    assert.equal(op.result.status, "prepared");
    assert.equal(op.result.prepare_stages.remote_inputs_staged, false);
    assert.equal(op.result.can_submit, false);
    assert.equal(sha(fs.readFileSync(path.join(op.result.workdir, "water.gjf"))), sha(fs.readFileSync(path.join(projectRoot, "water.gjf"))));
    await page.locator(`.wb-task-list button[data-task-id="${op.result.task_id}"]`).click();
    assert.ok(await page.getByRole("button", { name: "提交", exact: true }).isDisabled());
    await page.screenshot({ path: path.join(evidence, "production-task.png") });
    await page.getByText("操作参数与现有配置", { exact: true }).click();
    await page.getByRole("button", { name: "校验当前配置", exact: true }).click();
    await page.waitForFunction(() => /blocked|missing|required/.test(document.querySelector(".wb-task-body")?.textContent || ""));
    await page.getByRole("button", { name: "结果与历史", exact: true }).click();
    await page.frameLocator(".wb-results").locator("#workspace-title").waitFor();
    await page.screenshot({ path: path.join(evidence, "production-results.png") });
    await page.getByRole("button", { name: "项目文件", exact: true }).click();
    await page.locator(".jp-DirListing-item").filter({ hasText: "03_计算" }).dblclick();
    await page.locator(".jp-DirListing-item").filter({ hasText: path.basename(op.result.workdir) }).dblclick();
    const readonlyPath = `${path.relative(projectRoot, op.result.workdir)}/water.gjf`;
    const beforeReadonlyOpen = requests.length;
    await page.locator(".jp-DirListing-item").filter({ hasText: "water.gjf" }).dblclick();
    await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("只读"));
    const readonlyEditor = page.locator(".cm-content:visible");
    const readonlyText = await readonlyEditor.innerText();
    await readonlyEditor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("must not alter historical input");
    assert.equal(await readonlyEditor.innerText(), readonlyText);
    assert.equal(await page.getByRole("button", { name: "保存", exact: true }).isDisabled(), true);
    assert.equal(sha(fs.readFileSync(path.join(op.result.workdir, "water.gjf"))), op.result.source_input_identity["water.gjf"].sha256);
    assert.equal(requests.slice(beforeReadonlyOpen).filter(request => request.url.includes(encodeURI(readonlyPath)) && request.method !== "GET").length, 0);
    await page.screenshot({ path: path.join(evidence, "production-readonly-run.png") });
    const unexpectedResponses = responses.filter(response => !(response.status === 400 && response.url.endsWith("/config/check")));
    const runtimeErrors = errors.filter(error => !/Failed to load resource.*400/.test(error));
    assert.deepEqual(unexpectedResponses, []);
    assert.equal(runtimeErrors.length, 0, runtimeErrors.slice(0, 3).join("\n\n"));
    assert.equal(network.filter(url => /\/api\/(sessions|kernels|kernelspecs|terminals)|\/api\/translations|cdn\./.test(url)).length, 0);
    assert.equal(network.filter(url => !url.startsWith(new URL(origin).origin + "/") && !url.startsWith("data:")).length, 0);
    assert.equal(requests.filter(request => /\/(submit|cancel|probe)(?:\?|$)/.test(request.url)).length, 0);
    const result = { status: "passed", origin, project_id: project.id, project_root: projectRoot, input_sha256: sha(fs.readFileSync(path.join(projectRoot, "water.gjf"))), readme_sha256: contents.hash, task_id: op.result.task_id, run_directory: op.result.workdir, can_submit: op.result.can_submit, remote_inputs_staged: false, network_requests: network.length, external_requests: network.filter(url => !url.startsWith(new URL(origin).origin + "/") && !url.startsWith("data:")), runtime_errors: runtimeErrors, http_errors: unexpectedResponses, expected_missing_configuration: responses.filter(response => response.url.endsWith("/config/check")) };
    fs.writeFileSync(path.join(evidence, "production-result.json"), JSON.stringify(result, null, 2));
    fs.writeFileSync(path.join(evidence, "production-network.json"), JSON.stringify(network, null, 2));
    fs.writeFileSync(path.join(evidence, "production-writes.json"), JSON.stringify(requests, null, 2));
    console.log(JSON.stringify(result, null, 2));
  } catch (error) {
    await page.screenshot({ path: path.join(evidence, "production-failure.png") }).catch(() => {});
    fs.writeFileSync(path.join(evidence, "production-failure.json"), JSON.stringify({ error: error.stack, errors, responses, requests }, null, 2));
    throw error;
  } finally { await context.close(); await browser.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
