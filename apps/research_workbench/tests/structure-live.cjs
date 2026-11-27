"use strict";
// Real StructurePane + pinned WEAS against the ordinary production HTTP API.
// Supply an already registered, isolated validation project with the named
// scientific fixtures. Only uniquely named browser-* files are created here.
const fs = require("node:fs"), path = require("node:path"), http = require("node:http"), assert = require("node:assert/strict"), crypto = require("node:crypto");
const { chromium } = require("@playwright/test");
const evidence = process.env.CHEM_COMPUTE_FRONTEND_EVIDENCE;
const backend = process.env.CHEM_COMPUTE_WORKBENCH_URL;
const project = process.env.CHEM_COMPUTE_WORKBENCH_PROJECT;
if (!evidence || !backend || !project) throw new Error("Set external CHEM_COMPUTE_FRONTEND_EVIDENCE, CHEM_COMPUTE_WORKBENCH_URL, and isolated CHEM_COMPUTE_WORKBENCH_PROJECT.");
const apiRoot = `/api/projects/${encodeURIComponent(project)}`;
const stamp = `${Date.now()}-${process.pid}`, created = [], requests = [], errors = [], network = [];
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
const encoded = value => value.split("/").map(encodeURIComponent).join("/");
async function api(resource, method = "GET", body) {
  const response = await fetch(new URL(`${apiRoot}/${resource}`, backend), { method, headers: body === undefined ? undefined : { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  const result = await response.json(); assert.ok(response.ok, `${method} ${resource}: ${JSON.stringify(result)}`); return result;
}
const server = http.createServer((request, response) => {
  const url = new URL(request.url, "http://localhost");
  if (url.pathname.startsWith("/api/")) {
    const chunks = [];
    request.on("data", chunk => chunks.push(chunk));
    request.on("end", () => {
      const bytes = Buffer.concat(chunks), entry = { method: request.method, path: url.pathname, body: bytes.length ? JSON.parse(bytes.toString()) : null }; requests.push(entry);
      // Preserve the browser-facing loopback Host and Origin together, as an
      // ordinary reverse proxy does; API same-origin validation stays active.
      const forwarded = http.request(new URL(request.url, backend), { method: request.method, headers: request.headers }, incoming => {
        entry.status = incoming.statusCode; response.writeHead(incoming.statusCode, incoming.headers); incoming.pipe(response);
      });
      forwarded.on("error", error => { errors.push(error.stack); response.writeHead(502); response.end(); }); forwarded.end(bytes);
    }); return;
  }
  if (url.pathname === "/") { response.writeHead(200, { "Content-Type": "text/html; charset=utf-8" }); response.end('<!doctype html><html><head><meta charset="utf-8"></head><body class="jp-ThemedContainer" data-jp-theme-name="JupyterLab Light" data-jp-theme-light="true"><script src="/harness.js"></script></body></html>'); return; }
  const filename = path.join(evidence, "harness", path.basename(url.pathname));
  if (!fs.existsSync(filename)) { response.writeHead(404); response.end(); return; }
  response.writeHead(200, { "Content-Type": filename.endsWith(".js") ? "application/javascript" : "application/octet-stream" }); fs.createReadStream(filename).pipe(response);
});
(async () => {
  const names = ["POSCAR", "labelled.extxyz", "residues.gro", "ordered.cif", "slab.vasp", "water.gjf", "field-associated.extxyz"];
  const originals = Object.fromEntries(await Promise.all(names.map(async name => [name, await api(`structures/${encoded(name)}`)])));
  const propertiesPath = `browser-${stamp}-properties.extxyz`;
  const propertySource = '2\nLattice="4 0 0 0.5 4 0 0 0 4" Properties=species:S:1:pos:R:3:custom:R:1 pbc="T T T"\nSi 0 0 0 1.25\nSi 1 1 1 2.5\n';
  await api(`contents/${propertiesPath}`, "PUT", { base_sha256: null, type: "file", format: "text", content: propertySource }); created.push(propertiesPath);
  const partialPath = `browser-${stamp}-partial.cif`, orderedContent = await api("contents/ordered.cif");
  await api(`contents/${partialPath}`, "PUT", { base_sha256: null, type: "file", format: "text", content: orderedContent.content.replace(/^(Si1\s+Si\s+[^\n]+)\s1$/m, "$1 0.5") }); created.push(partialPath);
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ executablePath: process.env.CHEM_COMPUTE_BROWSER || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
  page.on("pageerror", error => errors.push(error.stack));
  await page.route("**/*", route => { const url = route.request().url(); network.push(url); return url.startsWith(origin + "/") || url.startsWith("data:") ? route.continue() : route.abort(); });
  const result = { browser: await browser.version(), viewport: { width: 1440, height: 1000 }, dpr: 1, project, created, checks: {}, source_hashes: Object.fromEntries(names.map(name => [name, originals[name].source_sha256])) };
  async function open(name) { await page.evaluate(async name => { const pane = window.structureTest.pane; pane.dispose(); await pane.open(name); }, name); assert.equal(await page.evaluate(() => window.structureTest.pane.path), name); }
  async function preview(operation, values = {}) {
    await page.evaluate(() => { window.structureTest.pane.modeling.node.open = true; });
    await page.getByLabel("候选构建操作", { exact: true }).selectOption(operation);
    for (const [key, value] of Object.entries(values)) await page.getByLabel(`候选 ${key}`, { exact: true }).fill(typeof value === "string" ? value : JSON.stringify(value));
    const response = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith("/preview"));
    await page.getByRole("button", { name: "预览候选", exact: true }).click(); await response;
    await page.waitForFunction(() => !window.structureTest.pane.modeling.accept.disabled || window.structureTest.pane.modeling.preview.textContent && !window.structureTest.pane.modeling.preview.textContent.includes("正在通过科学库"));
    assert.equal(await page.getByRole("button", { name: "采用到浏览器草稿", exact: true }).isEnabled(), true, await page.evaluate(() => window.structureTest.messages.at(-1)?.text));
    return page.evaluate(() => window.structureTest.pane.modeling.proposed);
  }
  async function saveAs(target, format) {
    await page.getByRole("button", { name: "另存为", exact: true }).click();
    await page.locator(".jp-Dialog select").selectOption(format); await page.locator(".jp-Dialog button").last().click();
    await page.getByRole("button", { name: "确认格式与列明损失", exact: true }).waitFor();
    const lossText = await page.locator(".jp-Dialog").innerText();
    await page.getByRole("button", { name: "确认格式与列明损失", exact: true }).click();
    await page.locator(".jp-Dialog input").fill(target); await page.locator(".jp-Dialog button").last().click();
    await page.waitForFunction(target => window.structureTest.pane.path === target || window.structureTest.messages.at(-1)?.error, target);
    assert.equal(await page.evaluate(() => window.structureTest.pane.path), target, await page.evaluate(() => window.structureTest.messages.at(-1)?.text)); created.push(target);
    assert.equal(await page.evaluate(() => window.structureTest.pane.dirty), false);
    return { loss_text: lossText, structure: await api(`structures/${encoded(target)}`) };
  }
  try {
    await page.goto(`${origin}/?project=${encodeURIComponent(project)}`); await page.waitForFunction(() => window.structureTest);
    await open("POSCAR");
    await page.evaluate(() => { const pane = window.structureTest.pane; pane.viewer.avr.selectedAtomsIndices = [0, 1]; pane.controls.refreshSelection(); });
    assert.match(await page.locator(".wb-selection-info").innerText(), /固定方向 abc · fractional 晶格分量/);
    const proposal = await preview("supercell", { repeat: [2, 1, 1] }); assert.equal(proposal.geometry.symbols.length, 4); assert.equal(proposal.geometry.constraints.length, 4);
    await page.getByRole("button", { name: "采用到浏览器草稿", exact: true }).click();
    await page.getByRole("button", { name: "撤销", exact: true }).click(); assert.equal(await page.evaluate(() => window.structureTest.pane.geometry().symbols.length), 2);
    await page.getByRole("button", { name: "重做", exact: true }).click(); assert.equal(await page.evaluate(() => window.structureTest.pane.geometry().symbols.length), 4);
    await page.evaluate(() => { const pane = window.structureTest.pane; pane.viewer.avr.selectedAtomsIndices = [1]; pane.viewer.ops.transform.TranslateOperation({ vector: [0.05, 0, 0] }); });
    const beforeSaveCamera = await page.evaluate(() => window.structureTest.cameraView(window.structureTest.pane.viewer));
    const candidate = await saveAs(`browser-${stamp}-supercell.vasp`, "vasp");
    assert.equal(candidate.structure.symbols.length, 4); assert.equal(candidate.structure.constraints.length, 4);
    assert.deepEqual(await page.evaluate(() => window.structureTest.cameraView(window.structureTest.pane.viewer)), beforeSaveCamera);
    assert.ok(requests.some(item => item.method === "PUT" && item.body?.candidate?.final_edit === true)); result.checks.candidate_native_final_edit = candidate;
    // Undo a coordinate operation after source IDs changed. Constraints must
    // follow the exact same alias map before a second ordinary save.
    await page.getByRole("button", { name: "撤销", exact: true }).click();
    assert.equal(await page.evaluate(() => { const geometry = window.structureTest.pane.geometry(); return geometry.constraints.every(item => geometry.site_ids.includes(item.site_id)); }), true);
    await page.getByRole("button", { name: "保存结构", exact: true }).click();
    await page.waitForFunction(() => !window.structureTest.pane.dirty); result.checks.saved_alias_undo_constraints = true;
    await open(propertiesPath); await preview("supercell", { repeat: [2, 1, 1] }); await page.getByRole("button", { name: "采用到浏览器草稿", exact: true }).click();
    assert.deepEqual(await page.evaluate(() => window.structureTest.pane.geometry().site_properties.custom), [1.25, 2.5, 1.25, 2.5]);
    await page.evaluate(() => { const pane = window.structureTest.pane; pane.viewer.avr.selectedAtomsIndices = [1]; pane.viewer.ops.transform.TranslateOperation({ vector: [0.1, 0, 0] }); });
    await preview("center", { vacuum: 3, axis: [2] }); await page.getByRole("button", { name: "采用到浏览器草稿", exact: true }).click();
    assert.deepEqual(await page.evaluate(() => window.structureTest.pane.candidate.steps.map(step => step.operation)), ["supercell", "coordinate_cell_edit", "center"]);
    const properties = await saveAs(`browser-${stamp}-properties-candidate.extxyz`, "extxyz"); assert.deepEqual(properties.structure.metadata.site_properties.custom, [1.25, 2.5, 1.25, 2.5]); result.checks.properties_roundtrip = properties;
    result.checks.intermediate_native_edit_replayed = true;
    await open("labelled.extxyz"); assert.equal(await page.getByRole("button", { name: "移动", exact: true }).isDisabled(), true);
    await preview("supercell", { repeat: [1, 1, 1] }); await page.getByRole("button", { name: "采用到浏览器草稿", exact: true }).click();
    assert.equal(await page.getByRole("button", { name: "移动", exact: true }).isEnabled(), true);
    const labelled = await saveAs(`browser-${stamp}-unlabelled.extxyz`, "extxyz"); assert.match(labelled.loss_text, /source_calculation_labels_removed/); assert.equal(labelled.structure.metadata.has_calculation_labels, false); result.checks.label_loss_ack = labelled;
    await open("residues.gro"); const groEditable = originals["residues.gro"].editable && originals["residues.gro"].capabilities.operations.coordinates.supported;
    assert.equal(await page.getByRole("button", { name: "移动", exact: true }).isEnabled(), groEditable);
    assert.equal(await page.getByRole("button", { name: "预览候选", exact: true }).isDisabled(), true);
    result.checks.gro_metadata = await page.evaluate(() => ({ metadata: window.structureTest.pane.source.metadata, capabilities: window.structureTest.pane.source.capabilities })); assert.deepEqual(result.checks.gro_metadata.metadata.residue_names, ["SOL", "SOL", "SOL"]);
    if (groEditable) {
      await page.evaluate(() => { const pane = window.structureTest.pane; pane.viewer.avr.selectedAtomsIndices = [0]; pane.viewer.ops.transform.TranslateOperation({ vector: [0.02, 0, 0] }); });
      const gro = await saveAs(`browser-${stamp}-residue-preserved.gro`, "gro"); assert.deepEqual(gro.structure.metadata.residue_names, result.checks.gro_metadata.metadata.residue_names); assert.deepEqual(gro.structure.metadata.atom_prefixes, result.checks.gro_metadata.metadata.atom_prefixes); assert.ok(Math.abs(gro.structure.positions[0][0] - 0.02) <= 1e-8); result.checks.gro_fixed_site_preserved = gro;
    }
    await open("ordered.cif"); assert.equal(await page.getByRole("button", { name: "移动", exact: true }).isDisabled(), true);
    await preview("center", { vacuum: 5, axis: [2] }); result.checks.cif_candidate_available = true;
    await open(partialPath); assert.equal(await page.locator(".wb-weas-stage canvas").count(), 0); assert.match(await page.locator(".wb-structure-unavailable").innerText(), /无序或部分占据/);
    assert.equal(await page.getByRole("button", { name: "预览候选", exact: true }).isDisabled(), true); result.checks.partial_cif_not_cast_to_ordered_atoms = await page.evaluate(() => window.structureTest.pane.source.metadata.species_occupancies);
    await open("slab.vasp"); const adsorption = await preview("adsorbate", { molecule_path: "water.gjf", molecule_index: 0, height: 2, position_xy: [1, 1], molecule_axis: [1, 0, 0], direction: [0, 0, 1] });
    assert.equal(adsorption.geometry.symbols.length, originals["slab.vasp"].symbols.length + originals["water.gjf"].symbols.length); assert.equal(adsorption.lineage.parameters.adsorbate_source.path, "water.gjf"); assert.ok(adsorption.contact_report); result.checks.adsorbate = adsorption;
    await page.screenshot({ path: path.join(evidence, "live-adsorbate-preview.png") });
    await open("field-associated.extxyz"); await page.evaluate(() => { const fields = window.structureTest.pane.fields; fields.node.open = true; });
    await page.getByLabel("场数据相对路径", { exact: true }).fill("nonorthogonal_origin.cube"); await page.getByLabel("等值面绝对值", { exact: true }).fill("0.5");
    await page.getByRole("button", { name: "加载派生网格", exact: true }).click(); await page.waitForFunction(() => !!window.structureTest.pane.fields.data);
    const fieldRequests = requests.filter(item => item.path.includes("/fields/")).length;
    result.checks.field = await page.evaluate(() => {
      const pane = window.structureTest.pane, data = pane.fields.data, manager = pane.viewer.avr.isosurfaceManager;
      const meshes = pane.viewer.tjs.scene.children.filter(object => object.userData?.type === "anyMesh");
      pane.viewer.tjs.camera.position.x += 1; pane.viewer.tjs.controls.update(); pane.viewer.tjs.render();
      const meshRecords = meshes.map(mesh => { mesh.geometry.computeBoundingBox(); return { name: mesh.name, userData: mesh.userData, min: mesh.geometry.boundingBox.min.toArray(), max: mesh.geometry.boundingBox.max.toArray(), material_opacity: mesh.material.opacity }; });
      // Independent reciprocal projection: the fixture values vary only with
      // x-index [-1.5,-.5,.5,1.5], so ±.5 surfaces must lie at fractional a=.5/.25.
      const cross = (u, v) => [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], dot = (u, v) => u.reduce((sum, value, i) => sum + value * v[i], 0);
      const normal = cross(data.cell[1], data.cell[2]), denominator = dot(data.cell[0], normal);
      const planes = meshes.filter(mesh => mesh.userData.materialIndex === 0).map(mesh => {
        const position = mesh.geometry.attributes.position, indices = mesh.geometry.index?.array || Array.from({ length: position.count }, (_, i) => i);
        const fractions = Array.from(indices, index => dot([position.getX(index) - data.origin[0], position.getY(index) - data.origin[1], position.getZ(index) - data.origin[2]], normal) / denominator);
        return { sign: mesh.userData.isosurface, fractional_a_min: Math.min(...fractions), fractional_a_max: Math.max(...fractions), referenced_vertices: fractions.length };
      });
      return { origin: data.origin, cell: data.cell, dimensions: data.dimensions, settings: manager.settings, mesh_count: meshes.length, meshes: meshRecords, planes, dirty: pane.dirty, metadata_text: pane.fields.metadata.textContent };
    });
    assert.deepEqual(result.checks.field.origin, [1.2, -2.3, 0.4]); assert.deepEqual(result.checks.field.dimensions, [4, 3, 3]); assert.equal(result.checks.field.settings.positive.isovalue, 0.5); assert.equal(result.checks.field.settings.negative.isovalue, -0.5); assert.ok(result.checks.field.mesh_count >= 2); assert.equal(result.checks.field.dirty, false);
    assert.match(result.checks.field.metadata_text, /source_byte_size/);
    for (const plane of result.checks.field.planes) { const expected = plane.sign === "positive" ? 0.5 : 0.25; assert.ok(Math.abs(plane.fractional_a_min - expected) < 1e-6 && Math.abs(plane.fractional_a_max - expected) < 1e-6, `${plane.sign} nonorthogonal/origin plane`); }
    await page.waitForTimeout(50); assert.equal(requests.filter(item => item.path.includes("/fields/")).length, fieldRequests); await page.getByRole("button", { name: "居中", exact: true }).click(); await page.screenshot({ path: path.join(evidence, "live-nonorthogonal-signed-field.png") });
    await page.evaluate(() => { const pane = window.structureTest.pane; pane.viewer.avr.selectedAtomsIndices = [0]; pane.viewer.ops.transform.TranslateOperation({ vector: [0.01, 0, 0] }); });
    assert.equal(await page.evaluate(() => window.structureTest.pane.fields.data), null); assert.equal(await page.evaluate(() => window.structureTest.pane.dirty), true); assert.equal(requests.filter(item => item.path.includes("/fields/")).length, fieldRequests); result.checks.geometry_edit_removes_stale_field = true;
    await page.getByRole("button", { name: "撤销", exact: true }).click(); await page.getByLabel("场网格各轴分辨率上限", { exact: true }).fill("[2,2,2]");
    await page.getByRole("button", { name: "加载派生网格", exact: true }).click(); await page.waitForFunction(() => !!window.structureTest.pane.fields.data);
    result.checks.explicit_field_downsample = await page.evaluate(() => ({ dimensions: window.structureTest.pane.fields.data.dimensions, source_dimensions: window.structureTest.pane.fields.data.source_dimensions, downsample: window.structureTest.pane.fields.data.downsample }));
    assert.deepEqual(result.checks.explicit_field_downsample.dimensions, [2, 2, 2]); assert.deepEqual(result.checks.explicit_field_downsample.source_dimensions, [4, 3, 3]);
    await open("water.gjf"); await page.evaluate(() => { const fields = window.structureTest.pane.fields; fields.node.open = true; });
    await page.getByLabel("场数据相对路径", { exact: true }).fill("nonorthogonal_origin.cube"); await page.getByRole("button", { name: "加载派生网格", exact: true }).click();
    await page.waitForFunction(() => window.structureTest.messages.at(-1)?.text.includes("不匹配")); assert.equal(await page.evaluate(() => window.structureTest.pane.fields.data), null); assert.equal(await page.evaluate(() => window.structureTest.pane.dirty), false); result.checks.mismatched_field_rejected = true;
    for (const name of names) assert.equal((await api(`structures/${encoded(name)}`)).source_sha256, originals[name].source_sha256, `${name} source preserved`);
    assert.deepEqual(errors, []); assert.deepEqual(network.filter(url => !url.startsWith(origin + "/") && !url.startsWith("data:")), []);
    fs.writeFileSync(path.join(evidence, "live-result.json"), JSON.stringify({ ...result, errors, requests, network, messages: await page.evaluate(() => window.structureTest.messages), scope: "real local ordinary HTTP scientific API, native browser editor; no remote scheduler" }, null, 2));
    console.log(JSON.stringify({ checks: Object.keys(result.checks), created, request_count: requests.length, errors }, null, 2));
  } catch (error) { await page.screenshot({ path: path.join(evidence, "live-failure.png") }).catch(() => {}); fs.writeFileSync(path.join(evidence, "live-failure.json"), JSON.stringify({ error: error.stack, errors, requests, messages: await page.evaluate(() => window.structureTest?.messages) }, null, 2)); throw error; }
  finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; }).finally(() => { server.closeAllConnections(); server.close(); });
