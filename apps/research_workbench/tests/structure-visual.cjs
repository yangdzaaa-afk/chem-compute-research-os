"use strict";
// Run after npm build. Harness webpack output and every image/log remain in the
// explicitly supplied external evidence directory, never in product assets.
const fs = require("node:fs"), path = require("node:path"), http = require("node:http"), assert = require("node:assert/strict"), crypto = require("node:crypto");
const { chromium } = require("@playwright/test");
const evidence = process.env.CHEM_COMPUTE_FRONTEND_EVIDENCE;
if (!evidence) throw new Error("Set CHEM_COMPUTE_FRONTEND_EVIDENCE to the external visual test directory.");
const fixtures = require("./structure-fixtures.cjs");
const requests = [], errors = [];
function structure(name) {
  let geometry = fixtures[name.replace(/\.xyz$/, "")];
  if (!geometry && /^(atoms|bonded)-\d+$/.test(name)) {
    const bonded = name.startsWith("bonded"), count = Number(name.split("-")[1]), side = Math.ceil(Math.cbrt(count)), spacing = bonded ? 2.3 : 2;
    geometry = { symbols: Array(count).fill(bonded ? "Si" : "C"), positions: Array.from({ length: count }, (_, i) => [i % side * spacing, Math.floor(i / side) % side * spacing, Math.floor(i / side / side) * spacing]), cell: [[side * spacing, 0, 0], [0, side * spacing, 0], [0, 0, side * spacing]], pbc: [bonded, bonded, bonded] };
  }
  return { ...geometry, site_ids: geometry.symbols.map((_, i) => `site:${i}`), constraints: [], source_sha256: crypto.createHash("sha256").update(JSON.stringify(geometry)).digest("hex"), path: name, format: "xyz", editable: true, blockers: [], capabilities: { operations: Object.fromEntries(["coordinates", "cell", "elements", "atom_count", "constraints"].map(name => [name, { supported: true, unit: name === "coordinates" ? "angstrom" : undefined }])), save_formats: [] } };
}
const server = http.createServer((request, response) => {
  const url = new URL(request.url, "http://localhost"); requests.push({ method: request.method, path: url.pathname });
  if (url.pathname.startsWith("/api/projects/visual/structures/")) { response.setHeader("Content-Type", "application/json"); response.end(JSON.stringify(structure(decodeURIComponent(url.pathname.split("/").pop())))); return; }
  const file = path.join(evidence, "harness", url.pathname === "/" ? "index.html" : path.basename(url.pathname));
  if (url.pathname === "/") { response.setHeader("Content-Type", "text/html; charset=utf-8"); response.end('<!doctype html><html><head><meta charset="utf-8"></head><body class="jp-ThemedContainer" data-jp-theme-name="JupyterLab Light" data-jp-theme-light="true"><script src="/harness.js"></script></body></html>'); return; }
  if (!fs.existsSync(file)) { response.writeHead(404); response.end(); return; }
  response.setHeader("Content-Type", file.endsWith(".js") ? "application/javascript" : "application/octet-stream"); fs.createReadStream(file).pipe(response);
});
(async () => {
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ executablePath: process.env.CHEM_COMPUTE_BROWSER || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: true, args: ["--enable-unsafe-swiftshader"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
  await page.addInitScript(() => {
    const originalAdd = EventTarget.prototype.addEventListener, originalRemove = EventTarget.prototype.removeEventListener, records = [];
    const capture = options => typeof options === "boolean" ? options : !!options?.capture;
    const tracked = target => target === window || target === document || target instanceof HTMLElement && target.classList.contains("wb-weas-stage");
    EventTarget.prototype.addEventListener = function(type, listener, options) { if (tracked(this) && !records.some(item => item.target === this && item.type === type && item.listener === listener && item.capture === capture(options))) records.push({ target: this, type, listener, capture: capture(options) }); return originalAdd.call(this, type, listener, options); };
    EventTarget.prototype.removeEventListener = function(type, listener, options) { const index = records.findIndex(item => item.target === this && item.type === type && item.listener === listener && item.capture === capture(options)); if (index >= 0) records.splice(index, 1); return originalRemove.call(this, type, listener, options); };
    window.structureListenerCounts = () => ({ window: records.filter(item => item.target === window).length, document: records.filter(item => item.target === document).length, host: records.filter(item => item.target instanceof HTMLElement).length, types: records.map(item => `${item.target === window ? "window" : item.target === document ? "document" : "host"}:${item.type}:${item.listener?.name || "anonymous"}`).sort() });
  });
  const network = [];
  page.on("pageerror", error => errors.push(error.stack));
  await page.route("**/*", route => { const url = route.request().url(); network.push(url); return url.startsWith(origin + "/") || url.startsWith("data:") ? route.continue() : route.abort(); });
  try {
    await page.goto(origin); await page.waitForFunction(() => window.structureTest);
    const result = { browser: await browser.version(), viewport: { width: 1440, height: 1000 }, dpr: 1, visual: {}, performance: [], resources: [], performance_method: { frames: 30, selections: 20, frame_time: "requestAnimationFrame interval plus native render", selection_time: "native pickSelection including adapter and synchronous redraw", triangles: "one explicit native frame, including its main/axes/legend render passes", high_capacity_case: "100000 atoms measured only, no 30 FPS or high-quality editing claim" }, baseline_listeners: await page.evaluate(() => window.structureListenerCounts()) };
    await page.evaluate(() => window.structureTest.pane.open("molecule.xyz"));
    result.visual = await page.evaluate(async () => {
      const test = window.structureTest, pane = test.pane, viewer = pane.viewer;
      const geometry = JSON.stringify(pane.geometry()); const before = test.cameraView(viewer);
      viewer.avr.selectedAtomsIndices = [0, 1]; viewer.avr.Measurement.measure([0, 1]);
      const oldSize = [viewer.tjs.renderers.MainRenderer.renderer.domElement.width, viewer.tjs.renderers.MainRenderer.renderer.domElement.height];
      const image = await test.exportPng(viewer, { width: 800, height: 600, transparent: true, cell: false, axes: false, labels: true, measurements: true, legend: false });
      const bitmap = await createImageBitmap(image), canvas = document.createElement("canvas"); canvas.width = bitmap.width; canvas.height = bitmap.height;
      const context = canvas.getContext("2d"); context.drawImage(bitmap, 0, 0); const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
      let transparent = 0, opaque = 0; for (let i = 3; i < pixels.length; i += 4) { if (!pixels[i]) transparent++; else opaque++; }
      const withLabels = new Uint8ClampedArray(pixels);
      const imageWithout = await test.exportPng(viewer, { width: 800, height: 600, transparent: true, cell: false, axes: false, labels: false, measurements: false, legend: false });
      const without = await createImageBitmap(imageWithout); context.clearRect(0, 0, 800, 600); context.drawImage(without, 0, 0); const noLabels = context.getImageData(0, 0, 800, 600).data;
      let changedPixels = 0; for (let i = 0; i < pixels.length; i += 4) if (withLabels[i] !== noLabels[i] || withLabels[i + 1] !== noLabels[i + 1] || withLabels[i + 2] !== noLabels[i + 2] || withLabels[i + 3] !== noLabels[i + 3]) changedPixels++;
      const config = pane.controls.viewConfig(); pane.controls.importView(config);
      const paletteConfig = JSON.parse(JSON.stringify(config)); paletteConfig.display.species.O.color = "#118866"; paletteConfig.display.atom_scale = 0.73;
      paletteConfig.image = { width: 900, height: 700, transparent: true, cell: false, axes: true, labels: true, measurements: false, legend: true };
      pane.controls.importView(paletteConfig); const restoredPalette = pane.controls.viewConfig();
      const paletteRestored = restoredPalette.display.species.O.color === "#118866" && restoredPalette.display.atom_scale === 0.73 && restoredPalette.image.width === 900 && restoredPalette.image.transparent === true && restoredPalette.image.measurements === false && restoredPalette.viewport.dpr === devicePixelRatio;
      pane.controls.importView(config);
      pane.controls.importView({ ...config, camera: { ...config.camera, type: "Perspective" } });
      pane.controls.importView(config);
      let atomsConfigRejected = false; try { pane.controls.importView({ ...config, atoms: { positions: [] } }); } catch { atomsConfigRejected = true; }
      let hugeBoundaryRejected = false; try { pane.controls.importView({ ...config, boundary: [[-100, 100], [-100, 100], [-100, 100]] }); } catch { hugeBoundaryRejected = true; }
      const after = test.cameraView(viewer);
      viewer.avr.selectedAtomsIndices = [0]; viewer.ops.transform.TranslateOperation({ vector: [0.1, 0, 0] });
      const dirtyBeforeView = pane.dirty, draft = JSON.stringify(pane.geometry()), draftCamera = test.cameraView(viewer);
      pane.controls.applyPreset("molecule.v1"); pane.controls.updateDisplay();
      const viewPreservesDraft = pane.dirty === dirtyBeforeView && JSON.stringify(pane.geometry()) === draft && JSON.stringify(test.cameraView(viewer)) === JSON.stringify(draftCamera);
      viewer.ops.undo(); const undoRestores = JSON.stringify(pane.geometry()) === geometry && pane.dirty === false;
      const gl = viewer.tjs.renderers.MainRenderer.renderer.getContext(), extension = gl.getExtension("WEBGL_debug_renderer_info");
      return { width: bitmap.width, height: bitmap.height, transparent_pixels: transparent, nontransparent_pixels: opaque, label_layer_changed_pixels: changedPixels, camera_restored: JSON.stringify(before) === JSON.stringify(after), resolution_restored: JSON.stringify(oldSize) === JSON.stringify([viewer.tjs.renderers.MainRenderer.renderer.domElement.width, viewer.tjs.renderers.MainRenderer.renderer.domElement.height]), geometry_unchanged: JSON.stringify(pane.geometry()) === geometry, atoms_config_rejected: atomsConfigRejected, palette_size_options_restored: paletteRestored, excessive_boundary_rejected: hugeBoundaryRejected, display_preserves_dirty_draft: viewPreservesDraft, undo_restores: undoRestores, gpu: extension ? gl.getParameter(extension.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER), png: Array.from(new Uint8Array(await image.arrayBuffer())) };
    });
    assert.equal(result.visual.width, 800); assert.equal(result.visual.height, 600);
    assert.ok(result.visual.transparent_pixels > 100000); assert.ok(result.visual.nontransparent_pixels > 1000); assert.ok(result.visual.label_layer_changed_pixels > 20);
    for (const field of ["camera_restored", "resolution_restored", "geometry_unchanged", "atoms_config_rejected", "palette_size_options_restored", "excessive_boundary_rejected", "display_preserves_dirty_draft", "undo_restores"]) assert.equal(result.visual[field], true, field);
    fs.writeFileSync(path.join(evidence, "transparent-label-export.png"), Buffer.from(result.visual.png)); delete result.visual.png;
    const lattice = await page.evaluate(() => {
      const cell = [[4.1, 0, 0], [1.2, 3.7, 0], [0.6, 0.9, 4.3]], fn = window.structureTest.latticeDirection;
      const direct = fn(cell, [1, 0, 0]), normal = fn(cell, [1, 0, 0], true);
      return { direct, normal, normal_dot_b: normal.reduce((sum, value, i) => sum + value * cell[1][i], 0), normal_dot_c: normal.reduce((sum, value, i) => sum + value * cell[2][i], 0) };
    });
    assert.ok(Math.abs(lattice.normal_dot_b) < 1e-9 && Math.abs(lattice.normal_dot_c) < 1e-9); assert.notDeepEqual(lattice.direct, lattice.normal); result.lattice = lattice;
    await page.evaluate(() => window.structureTest.pane.open("triclinic.xyz"));
    await page.getByLabel("周期显示扩展", { exact: true }).fill("1"); await page.getByLabel("周期显示扩展", { exact: true }).dispatchEvent("change");
    await page.getByRole("button", { name: "居中", exact: true }).click();
    const imageTargets = await page.evaluate(() => {
      const pane = window.structureTest.pane, viewer = pane.viewer, avr = viewer.avr, manager = viewer.selectionManager;
      const Vector = viewer.tjs.camera.position.constructor; viewer.tjs.updateCameraAndControls({ direction: [0.31, 0.47, 1] });
      // Fit after choosing a non-symmetry view to make individual image centres
      // visible; the test then sends actual browser mouse clicks to the picker.
      pane.controls.toolbar.querySelectorAll("button").forEach(button => { if (button.textContent === "居中") button.click(); });
      const rect = viewer.tjs.updateViewerRect(), matches = [];
      avr.imageAtomsList.forEach(([index, offset], instanceId) => {
        if (index !== 0) return;
        const position = new Vector(...avr.atoms.positions[index]); avr.atoms.cell.forEach((row, axis) => position.addScaledVector(new Vector(...row), offset[axis]));
        const projected = position.clone().project(viewer.tjs.camera), x = rect.left + (projected.x + 1) * rect.width / 2, y = rect.top + (1 - projected.y) * rect.height / 2;
        manager.raycaster.setFromCamera({ x: projected.x, y: projected.y }, viewer.tjs.camera);
        const hit = manager.raycaster.intersectObjects(viewer.tjs.scene.children, true).find(item => item.object === avr.atomManager.meshes.image || item.object === avr.atomManager.meshes.atom);
        if (hit?.object === avr.atomManager.meshes.image && hit.instanceId === instanceId && x > rect.left && x < rect.right && y > rect.top && y < rect.bottom) matches.push({ index, offset, x, y, position: position.toArray() });
      });
      return matches.slice(0, 2);
    });
    assert.equal(imageTargets.length, 2, "two visible images of the same real site");
    for (const target of imageTargets) await page.mouse.click(target.x, target.y);
    await page.getByRole("button", { name: "测量", exact: true }).click();
    result.periodic_images = await page.evaluate(() => {
      const pane = window.structureTest.pane; return { sites: pane.controls.selectedSites, native_selected: pane.viewer.avr.selectedAtomsIndices, real_sites: pane.geometry().site_ids, source_count: pane.source.symbols.length, dirty: pane.dirty, measurement: pane.controls.measurements.children.find(object => object.isCSS2DObject)?.element.textContent };
    });
    assert.equal(result.periodic_images.sites.length, 2); assert.deepEqual(result.periodic_images.native_selected, [0]); assert.equal(result.periodic_images.real_sites.length, result.periodic_images.source_count); assert.equal(result.periodic_images.dirty, false);
    const imageDistance = Math.hypot(...imageTargets[0].position.map((value, axis) => value - imageTargets[1].position[axis]));
    assert.equal(result.periodic_images.measurement, `${imageDistance.toFixed(4)} Å`); result.periodic_images.target_distance = imageDistance; result.periodic_images.clicked_targets = imageTargets;
    await page.getByLabel("显示预设", { exact: true }).selectOption("coordination.v1");
    result.coordination = await page.evaluate(() => ({ vertices: window.structureTest.pane.viewer.avr.polyhedraManager.mesh?.geometry?.attributes.position.count || 0, dirty: window.structureTest.pane.dirty, note: window.structureTest.pane.controls.polyNote.textContent }));
    assert.ok(result.coordination.vertices > 0); assert.equal(result.coordination.dirty, false); await page.screenshot({ path: path.join(evidence, "coordination-preview.png") });
    for (const count of process.env.CHEM_COMPUTE_STRUCTURE_BONDED ? [1000, 10000] : process.env.CHEM_COMPUTE_STRUCTURE_QUICK ? [100] : [100, 1000, 10000, 100000]) {
      const measurement = await page.evaluate(async ({ count, statsOnly, bonded }) => {
        const test = window.structureTest, pane = test.pane;
        pane.dispose(); const started = performance.now(); await pane.open(`${bonded ? "bonded" : "atoms"}-${count}`); const load = performance.now() - started;
        const viewer = pane.viewer, renderer = viewer.tjs.renderers.MainRenderer.renderer;
        const samples = [], frameTimes = []; renderer.info.autoReset = false;
        for (let i = 0; i < (statsOnly ? 0 : 30); i++) { const start = performance.now(); renderer.info.reset(); viewer.tjs.camera.position.x += 0.01; viewer.tjs.camera.lookAt(viewer.tjs.controls.target); await new Promise(requestAnimationFrame); viewer.tjs.render(); frameTimes.push(performance.now() - start); }
        const rect = pane.stage.getBoundingClientRect();
        for (let i = 0; i < (statsOnly ? 0 : 20); i++) { const start = performance.now(); renderer.info.reset(); viewer.selectionManager.pickSelection({ clientX: rect.left + rect.width * (0.4 + i % 5 * 0.04), clientY: rect.top + rect.height * (0.4 + Math.floor(i / 5) * 0.05) }); viewer.tjs.render(); samples.push(performance.now() - start); }
        samples.sort((a, b) => a - b); frameTimes.sort((a, b) => a - b);
        renderer.info.reset(); viewer.tjs.render();
        const avr = viewer.avr, sphere = avr.atomManager.meshes.atom?.geometry?.parameters;
        return { atoms: count, periodic_images: avr.imageAtomsList.length, bonds: avr.bondManager.bondList.length, atom_labels: avr.ALManager.labels.length, quality: { preset: pane.controls.preset.value, model_style: avr.modelStyle, atom_scale: avr.atomScale, bond_radius: avr.bondManager.bondRadius, sphere_width_segments: sphere?.widthSegments, sphere_height_segments: sphere?.heightSegments }, configuration_only: statsOnly, load_ms: load, ...(!statsOnly ? { fps: 1000 / (frameTimes.reduce((a, b) => a + b, 0) / frameTimes.length), frame_p95_ms: frameTimes[Math.floor(frameTimes.length * 0.95)], selection_p95_ms: samples[Math.floor(samples.length * 0.95)] } : {}), rendered_triangles: renderer.info.render.triangles, geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures, js_heap_bytes: performance.memory?.usedJSHeapSize };
      }, { count, statsOnly: !!process.env.CHEM_COMPUTE_STRUCTURE_STATS, bonded: !!process.env.CHEM_COMPUTE_STRUCTURE_BONDED });
      if (process.env.CHEM_COMPUTE_STRUCTURE_BONDED) assert.ok(measurement.bonds > 0 && measurement.quality.preset === "crystal.v1", "bonded periodic crystal default display");
      result.performance.push(measurement); fs.writeFileSync(path.join(evidence, "performance-progress.json"), JSON.stringify(result, null, 2));
    }
    for (let iteration = 0; iteration < 6; iteration++) {
      const resource = await page.evaluate(async iteration => {
        const pane = window.structureTest.pane; pane.dispose(); await pane.open("triclinic.xyz"); const renderer = pane.viewer.tjs.renderers.MainRenderer.renderer;
        const before = { geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures, labels: document.querySelectorAll(".wb-weas-stage [style*=transform]").length, canvas: document.querySelectorAll(".wb-weas-stage canvas").length, heap: performance.memory?.usedJSHeapSize };
        pane.dispose(); return { iteration, before, after: { geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures, labels: document.querySelectorAll(".wb-weas-stage [style*=transform]").length, canvas: document.querySelectorAll(".wb-weas-stage canvas").length, context_lost: renderer.getContext().isContextLost(), listeners: window.structureListenerCounts() } };
      }, iteration); result.resources.push(resource);
    }
    assert.ok(result.resources.every(item => item.after.canvas === 0 && item.after.labels === 0 && item.after.context_lost));
    assert.ok(result.resources.every(item => ["window", "document", "host"].every(target => item.after.listeners[target] <= result.baseline_listeners[target])), `native global/host listeners do not exceed the baseline: ${JSON.stringify({ baseline: result.baseline_listeners, after: result.resources.map(item => item.after.listeners) })}`);
    assert.ok(result.resources.every(item => JSON.stringify(item.after.listeners) === JSON.stringify(result.resources[0].after.listeners)), "repeated native open/release keeps identical listener counts and identities by event type");
    assert.equal(requests.filter(request => request.method !== "GET").length, 0);
    assert.deepEqual(errors, []); assert.deepEqual(network.filter(url => !url.startsWith(origin + "/") && !url.startsWith("data:")), []);
    const outputName = process.env.CHEM_COMPUTE_STRUCTURE_BONDED ? "visual-bonded-result.json" : process.env.CHEM_COMPUTE_STRUCTURE_STATS ? "visual-configuration-result.json" : process.env.CHEM_COMPUTE_STRUCTURE_QUICK ? "visual-quick-result.json" : "visual-result.json";
    fs.writeFileSync(path.join(evidence, outputName), JSON.stringify({ ...result, errors, network, requests, scope: "native browser rendering and local adapter; mock scientific inputs, no scheduler execution" }, null, 2)); console.log(JSON.stringify({ ...result, errors }, null, 2));
  } catch (error) { await page.screenshot({ path: path.join(evidence, "visual-failure.png") }).catch(() => {}); fs.writeFileSync(path.join(evidence, "visual-failure.json"), JSON.stringify({ error: error.stack, errors, requests }, null, 2)); throw error; }
  finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; }).finally(() => { server.closeAllConnections(); server.close(); });
