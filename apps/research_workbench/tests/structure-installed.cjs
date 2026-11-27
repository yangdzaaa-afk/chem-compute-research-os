"use strict";
// Actual shipped page smoke; no harness, debug globals, scheduler or model.
const fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict"), crypto = require("node:crypto");
const { chromium } = require("@playwright/test");
const origin = process.env.CHEM_COMPUTE_WORKBENCH_URL?.replace(/\/$/, ""), project = process.env.CHEM_COMPUTE_WORKBENCH_PROJECT, evidence = process.env.CHEM_COMPUTE_FRONTEND_EVIDENCE;
if (!origin || !project || !evidence || !["127.0.0.1", "localhost"].includes(new URL(origin).hostname)) throw new Error("Explicit loopback CHEM_COMPUTE_WORKBENCH_URL, isolated CHEM_COMPUTE_WORKBENCH_PROJECT, and external CHEM_COMPUTE_FRONTEND_EVIDENCE required.");
fs.mkdirSync(evidence, { recursive: true });
const stamp = `${Date.now()}-${process.pid}`, apiRoot = `${origin}/api/projects/${encodeURIComponent(project)}`, errors = [], network = [], writes = [], fieldRequests = [], created = [];
const hash = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
async function api(resource, method = "GET", body) { const response = await fetch(`${apiRoot}/${resource}`, { method, headers: body === undefined ? undefined : { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) }); const data = await response.json(); assert.ok(response.ok, `${method} ${resource}: ${JSON.stringify(data)}`); return data; }
(async () => {
  const source = await api("structures/POSCAR"), textPath = `installed-${stamp}.txt`, candidatePath = `installed-${stamp}.vasp`;
  await api(`contents/${textPath}`, "PUT", { base_sha256: null, type: "file", format: "text", content: "explicit installed file smoke\n" }); created.push(textPath);
  const browser = await chromium.launch({ executablePath: process.env.CHEM_COMPUTE_BROWSER || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
  page.on("pageerror", error => errors.push(error.stack));
  page.on("request", request => { network.push(request.url()); if (request.method() !== "GET") writes.push({ method: request.method(), url: request.url(), body: request.postDataJSON() }); if (request.url().includes("/fields/")) fieldRequests.push(request.url()); });
  await page.route("**/*", route => route.request().url().startsWith(origin + "/") || route.request().url().startsWith("data:") ? route.continue() : route.abort());
  async function openStructure(name) {
    await page.getByRole("button", { name: "项目文件", exact: true }).click();
    await page.locator(".wb-workspace:not([hidden]) .jp-DirListing-item").filter({ has: page.locator(".jp-DirListing-itemText", { hasText: new RegExp(`^${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`) }) }).click();
    await page.getByRole("button", { name: "打开结构", exact: true }).click(); await page.locator(".wb-workspace:not([hidden]) .wb-weas-stage canvas").waitFor();
    await page.waitForFunction(name => document.querySelector(".wb-workspace:not([hidden]) .wb-view-structure .wb-input-status")?.textContent.startsWith(name + " ·"), name);
  }
  try {
    await page.goto(`${origin}/?project=${encodeURIComponent(project)}`); await page.getByLabel("当前项目", { exact: true }).selectOption(project);
    await page.locator(".wb-workspace:not([hidden]) .jp-DirListing-item").filter({ hasText: textPath }).dblclick();
    const editor = page.locator(".cm-content:visible"); await editor.click(); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.insertText("installed explicit save verified\n");
    assert.equal((await api(`contents/${textPath}`)).content, "explicit installed file smoke\n");
    await page.getByRole("button", { name: "保存", exact: true }).click(); await page.waitForFunction(() => document.querySelector(".wb-file-status")?.textContent.includes("已保存"));
    const contents = await api(`contents/${textPath}`); assert.equal(contents.content, "installed explicit save verified\n");
    await openStructure("POSCAR");
    const candidateSummary = page.getByText("构建候选 · 预览 → 采用 → 另存", { exact: true }); await candidateSummary.click();
    await page.getByLabel("候选构建操作", { exact: true }).selectOption("supercell"); await page.getByLabel("候选 repeat", { exact: true }).fill("[2,1,1]");
    await page.getByRole("button", { name: "预览候选", exact: true }).click(); await page.getByRole("button", { name: "采用到浏览器草稿", exact: true }).waitFor({ state: "visible" });
    await page.waitForFunction(() => !Array.from(document.querySelectorAll("button")).find(button => button.textContent === "采用到浏览器草稿")?.disabled);
    await page.getByRole("button", { name: "采用到浏览器草稿", exact: true }).click();
    assert.equal(await page.locator(".wb-weas-stage").getAttribute("data-atom-count"), "4");
    await page.getByRole("button", { name: "撤销", exact: true }).click(); assert.equal(await page.locator(".wb-weas-stage").getAttribute("data-atom-count"), "2");
    await page.getByRole("button", { name: "重做", exact: true }).click(); assert.equal(await page.locator(".wb-weas-stage").getAttribute("data-atom-count"), "4");
    await page.getByRole("button", { name: "另存为", exact: true }).click(); await page.locator(".jp-Dialog select").selectOption("vasp"); await page.locator(".jp-Dialog button").last().click();
    await page.getByRole("button", { name: "确认格式与列明损失", exact: true }).click(); await page.locator(".jp-Dialog input").fill(candidatePath); await page.locator(".jp-Dialog button").last().click();
    await page.waitForFunction(name => document.querySelector(".wb-workspace:not([hidden]) .wb-view-structure .wb-input-status")?.textContent.startsWith(name + " · 已保存"), candidatePath); created.push(candidatePath);
    const saved = await api(`structures/${candidatePath}`); assert.equal(saved.symbols.length, 4); assert.equal(saved.constraints.length, 4); assert.equal((await api("structures/POSCAR")).source_sha256, source.source_sha256);
    await page.getByRole("button", { name: "导出 PNG", exact: true }).click(); await page.getByLabel("PNG 宽度", { exact: true }).fill("800"); await page.getByLabel("PNG 高度", { exact: true }).fill("600"); await page.getByText("透明背景", { exact: true }).locator("input").check();
    const downloadEvent = page.waitForEvent("download"); await page.getByRole("button", { name: "下载 PNG", exact: true }).click(); const png = await downloadEvent; const imagePath = path.join(evidence, "installed-export.png"); await png.saveAs(imagePath);
    const bytes = fs.readFileSync(imagePath); assert.equal(bytes.readUInt32BE(16), 800); assert.equal(bytes.readUInt32BE(20), 600);
    const image = await page.evaluate(async base64 => { const data = Uint8Array.from(atob(base64), char => char.charCodeAt(0)), bitmap = await createImageBitmap(new Blob([data], { type: "image/png" })), canvas = document.createElement("canvas"); canvas.width = bitmap.width; canvas.height = bitmap.height; const ctx = canvas.getContext("2d"); ctx.drawImage(bitmap, 0, 0); const pixels = ctx.getImageData(0, 0, bitmap.width, bitmap.height).data; let transparent = 0; for (let i = 3; i < pixels.length; i += 4) if (pixels[i] === 0) transparent++; return { width: bitmap.width, height: bitmap.height, transparent_pixels: transparent }; }, bytes.toString("base64")); assert.ok(image.transparent_pixels > 100000);
    await page.screenshot({ path: path.join(evidence, "installed-candidate.png") });
    await openStructure("field-associated.extxyz"); await page.getByText("场数据与等值面", { exact: true }).click(); await page.getByLabel("场数据相对路径", { exact: true }).fill("nonorthogonal_origin.cube"); await page.getByLabel("等值面绝对值", { exact: true }).fill("0.5");
    await page.getByRole("button", { name: "加载派生网格", exact: true }).click(); await page.getByText(/原网格 4 × 3 × 3 → 显示 4 × 3 × 3/).waitFor();
    const fieldLoadCount = fieldRequests.length, stage = page.locator(".wb-workspace:not([hidden]) .wb-weas-stage"), rect = await stage.boundingBox(); await page.mouse.move(rect.x + rect.width / 2, rect.y + rect.height / 2); await page.mouse.wheel(0, -100); await page.mouse.down(); await page.mouse.move(rect.x + rect.width / 2 + 50, rect.y + rect.height / 2 + 20, { steps: 4 }); await page.mouse.up(); assert.equal(fieldRequests.length, fieldLoadCount);
    await page.screenshot({ path: path.join(evidence, "installed-field.png") }); await page.getByRole("button", { name: "释放三维资源", exact: true }).click(); assert.equal(await stage.locator("canvas").count(), 0);
    await openStructure("water.gjf"); assert.equal(await page.locator(".wb-workspace:not([hidden]) .wb-weas-stage canvas").count(), 1);
    const manifestBytes = Buffer.from(await (await fetch(origin + "/workbench-assets/asset-manifest.json")).arrayBuffer()), manifest = JSON.parse(manifestBytes);
    const runtimeBytes = Buffer.from(await (await fetch(origin + "/workbench-assets/workbench.js")).arrayBuffer()); assert.equal(hash(runtimeBytes), manifest.sha256["workbench-assets/workbench.js"]);
    assert.deepEqual(errors, []); assert.equal(network.filter(url => !url.startsWith(origin + "/") && !url.startsWith("data:")).length, 0); assert.equal(writes.filter(item => /\/(submit|cancel|probe)(?:\?|$)/.test(item.url)).length, 0);
    const result = { status: "passed", origin, project, created, browser: await browser.version(), actual_page: "workbench.html; shipped assets; no test harness", checks: ["Jupyter explicit text save", "native candidate preview/adopt/UndoRedo", "scientific candidate new file/readback with source preserved", "exact transparent PNG download", "associated signed field and local camera interaction", "release/reopen native viewer", "same-origin offline runtime", "installed manifest/runtime hash"], image, network_requests: network.length, field_requests: fieldRequests.length, errors, manifest_sha256: hash(manifestBytes), runtime_sha256: hash(runtimeBytes), writes };
    fs.writeFileSync(path.join(evidence, "installed-result.json"), JSON.stringify(result, null, 2)); console.log(JSON.stringify(result, null, 2));
  } catch (error) { await page.screenshot({ path: path.join(evidence, "installed-failure.png") }).catch(() => {}); fs.writeFileSync(path.join(evidence, "installed-failure.json"), JSON.stringify({ error: error.stack, errors, network, writes }, null, 2)); throw error; }
  finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
