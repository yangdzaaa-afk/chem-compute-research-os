import { BufferGeometry, Color, Group, Line, LineBasicMaterial, Vector2, Vector3 } from "three";
import { CSS2DObject } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { cameraView, CameraView, download, exportPng, fitVisible, Geometry, ImageOptions, latticeDirection, NativeViewer, restoreCamera, Structure, Triple } from "./structure-visuals";

type ViewConfig = {
  schema_version: "chem_compute.structure_view.v1"; source_sha256: string;
  preset: string; background: string; camera: CameraView; labels: string;
  cell: boolean; axes: boolean; legend: boolean; boundary: number[][];
  image?: { width: number; height: number } & Partial<ImageOptions>;
  viewport?: { width: number; height: number; dpr: number };
  display?: { atom_scale: number; bond_radius?: number; species: Record<string, { color: string; radius: number }> };
};
type ImageSite = { index: number; offset: Triple };
function section(title: string, open = false): HTMLDetailsElement {
  const details = document.createElement("details"); details.open = open;
  const summary = document.createElement("summary"); summary.textContent = title; details.append(summary); return details;
}
function select(label: string, options: [string, string][], action: (value: string) => void): HTMLSelectElement {
  const input = document.createElement("select"); input.setAttribute("aria-label", label);
  options.forEach(([value, text]) => { const option = document.createElement("option"); option.value = value; option.textContent = text; input.append(option); });
  input.onchange = () => action(input.value); return input;
}

/** Container controls delegate selection, model styles, transform operations,
 * measurements and undo to pinned WEAS. Geometry remains in its native model. */
export class StructureControls {
  readonly sidebar = document.createElement("aside");
  readonly toolbar = document.createElement("div");
  readonly selection = document.createElement("div");
  readonly loading = document.createElement("div");
  private viewer: NativeViewer | null = null;
  private source: Structure | null = null;
  private readonly cleanup: (() => void)[] = [];
  private readonly nativeDetails = section("原生高级操作");
  private readonly selectedSites: ImageSite[] = [];
  private readonly measurements = new Group();
  private readonly elementLegend = document.createElement("div");
  private readonly preset: HTMLSelectElement;
  private readonly background: HTMLSelectElement;
  private readonly labels: HTMLSelectElement;
  private readonly cell: HTMLInputElement;
  private readonly axes: HTMLInputElement;
  private readonly legend: HTMLInputElement;
  private readonly polyhedron = section("配位多面体");
  private readonly polyCenter: HTMLSelectElement;
  private readonly polyNeighbor = document.createElement("input");
  private readonly polyDistance = document.createElement("input");
  private readonly polyOpacity = document.createElement("input");
  private readonly polyNote = document.createElement("p");
  private readonly editButtons: [HTMLButtonElement, string][] = [];
  private modeButtons: HTMLButtonElement[] = [];
  private candidateEditing = false;
  private currentGeometry: (() => Geometry) | null = null;
  private imageSize = { width: 1600, height: 1200 };
  private lastImageOptions: ImageOptions | null = null;

  constructor(readonly stage: HTMLElement, readonly notify: (text: string, error?: boolean) => void) {
    this.toolbar.className = "wb-structure-tools"; this.sidebar.className = "wb-structure-inspector";
    this.sidebar.setAttribute("aria-label", "结构显示与编辑检查器");
    this.loading.className = "wb-structure-loading"; this.loading.setAttribute("role", "status"); this.loading.hidden = true;
    this.addButton("撤销", "Ctrl/Cmd+Z", () => this.viewer?.ops.undo());
    this.addButton("重做", "Ctrl/Cmd+Y", () => this.viewer?.ops.redo());
    this.preset = select("显示预设", [["molecule.v1", "分子球棍 · v1"], ["crystal.v1", "晶体 · v1"], ["coordination.v1", "透明配位 · v1"]], value => this.applyPreset(value));
    this.toolbar.append(this.preset);
    const selectionMode = this.addButton("选择", "点击 / Shift框选 · Ctrl+F原生操作搜索", () => { this.stage.focus(); this.viewer?.eventHandlers.transformControls.exitMode(); this.markMode("选择"); });
    const translateMode = this.addButton("移动", "G · 移动选中原子", () => { this.nativeTransform("translate"); this.markMode("移动"); });
    const rotateMode = this.addButton("旋转", "R · 旋转选中原子", () => { this.nativeTransform("rotate"); this.markMode("旋转"); });
    this.modeButtons = [selectionMode, translateMode, rotateMode]; this.markMode("选择");
    this.editButtons.push([translateMode, "coordinates"], [rotateMode, "coordinates"]);
    this.addButton("测量", "M · 距离 / 角度 / 二面角", () => this.measure());
    this.addButton("居中", "适配当前可见原子与晶胞，不改变坐标", () => { if (this.viewer) fitVisible(this.viewer); });
    const direction = select("观察方向", [["", "观察方向"], ["x", "沿 Cartesian X"], ["y", "沿 Cartesian Y"], ["z", "沿 Cartesian Z"], ["a", "沿晶向 a"], ["b", "沿晶向 b"], ["c", "沿晶向 c"], ["normal", "晶面 (hkl) 法向…"]], value => {
      if (!this.viewer || !value) return;
      try {
        let vector: Triple;
        if (value === "normal") {
          const text = window.prompt("晶面指数 h k l（倒易晶格法向；与直接晶向不同）", "0 0 1"); if (!text) return;
          const hkl = text.trim().split(/[ ,]+/).map(Number);
          if (hkl.length !== 3 || !hkl.every(Number.isFinite)) throw new Error("请输入三个有限的晶面指数。");
          vector = latticeDirection(this.viewer.avr.atoms.cell, hkl as Triple, true);
        } else {
          const index = "xyz".includes(value) ? "xyz".indexOf(value) : "abc".indexOf(value);
          const basis: Triple = [0, 0, 0]; basis[index] = 1;
          vector = "abc".includes(value) ? latticeDirection(this.viewer.avr.atoms.cell, basis) : basis;
        }
        this.viewer.tjs.updateCameraAndControls({ direction: vector });
        fitVisible(this.viewer);
      } catch (error) { this.notify(String(error), true); }
      direction.value = "";
    });
    this.toolbar.append(direction);
    this.addButton("导出 PNG", "透明 / 尺寸 / 图层", () => this.exportDialog());
    const display = section("显示", true);
    this.background = select("三维背景", [["#ffffff", "白色背景"], ["#f1f3f5", "浅灰背景"], ["#202734", "深色背景"]], () => this.updateDisplay());
    this.labels = select("原子标签", [["None", "不显示全原子标签"], ["Symbol", "元素标签"], ["Index", "站点序号"]], () => this.updateDisplay());
    display.append(this.background, this.labels);
    this.cell = this.checkbox(display, "晶胞边框", true, () => this.updateDisplay());
    this.axes = this.checkbox(display, "晶轴 a / b / c", true, () => this.updateDisplay());
    this.legend = this.checkbox(display, "元素图例", true, () => this.updateDisplay());
    const periodic = document.createElement("input"); periodic.type = "number"; periodic.min = "0"; periodic.max = "2"; periodic.step = "0.1"; periodic.value = "0";
    periodic.setAttribute("aria-label", "周期显示扩展");
    periodic.onchange = () => {
      if (!this.viewer) return;
      const extension = Number(periodic.value);
      if (!Number.isFinite(extension) || extension < 0 || extension > 2) { this.notify("周期扩展范围为 0–2 个晶胞。", true); return; }
      const count = this.viewer.avr.atoms.symbols.length * Math.pow(1 + 2 * extension, 3);
      if (count > 150000) { this.notify(`此显示范围约 ${Math.ceil(count)} 个副本，超过当前显示上限；请缩小范围。`, true); return; }
      this.viewer.avr.boundary = this.viewer.avr.atoms.pbc.map((pbc: boolean) => pbc ? [-extension - 0.001, 1 + extension + 0.001] : [0, 1]);
      this.notify("周期副本只用于显示；保存仍只包含真实站点。点击副本会定位原 site_id 与格平移。");
    };
    const periodicLabel = document.createElement("label"); periodicLabel.textContent = "周期显示扩展 / 胞 "; periodicLabel.append(periodic); display.append(periodicLabel);
    const viewButtons = document.createElement("div"); viewButtons.className = "wb-inspector-actions";
    const saveView = document.createElement("button"); saveView.textContent = "导出视图配置"; saveView.onclick = () => this.exportView();
    const loadView = document.createElement("button"); loadView.textContent = "载入视图配置"; const file = document.createElement("input"); file.type = "file"; file.accept = ".json,application/json";
    file.onchange = () => { if (file.files?.[0]) void file.files[0].text().then(text => this.importView(JSON.parse(text))).catch(error => notify(String(error), true)); };
    loadView.onclick = () => file.click(); viewButtons.append(saveView, loadView); display.append(viewButtons);
    const viewHint = document.createElement("small"); viewHint.textContent = "视图配置只保存受支持的相机、预设、元素颜色/显示半径、显示尺度、图层、周期范围与 PNG 选项；不保存原子或全部原生高级状态。"; display.append(viewHint);
    const selected = section("选择与测量", true); this.selection.className = "wb-selection-info"; selected.append(this.selection);
    const clear = document.createElement("button"); clear.textContent = "清除测量"; clear.onclick = () => { this.viewer?.avr.Measurement.measure([]); this.clearMeasurements(); }; selected.append(clear);
    this.polyCenter = select("多面体中心元素", [], () => {});
    this.polyNeighbor.placeholder = "邻居元素，例如 O"; this.polyNeighbor.setAttribute("aria-label", "多面体邻居元素");
    this.polyDistance.type = "number"; this.polyDistance.min = "0"; this.polyDistance.step = "0.1"; this.polyDistance.value = "2.5"; this.polyDistance.setAttribute("aria-label", "配位距离上限 (Å)");
    this.polyOpacity.type = "range"; this.polyOpacity.min = "0.05"; this.polyOpacity.max = "0.9"; this.polyOpacity.step = "0.05"; this.polyOpacity.value = "0.3"; this.polyOpacity.setAttribute("aria-label", "多面体透明度");
    const polyApply = document.createElement("button"); polyApply.textContent = "显示配位多面体"; polyApply.onclick = () => this.showPolyhedra();
    this.polyhedron.append(this.polyCenter, this.polyNeighbor, this.polyDistance, this.polyOpacity, polyApply, this.polyNote);
    this.elementLegend.className = "wb-element-legend";
    this.sidebar.append(display, this.elementLegend, selected, this.polyhedron, this.nativeDetails);
  }

  private addButton(text: string, title: string, action: () => void): HTMLButtonElement {
    const button = document.createElement("button"); button.textContent = text; button.title = title;
    button.onclick = () => { try { action(); } catch (error) { this.notify(String(error), true); } }; this.toolbar.append(button); return button;
  }
  private markMode(label: string): void { this.modeButtons.forEach(button => button.setAttribute("aria-pressed", String(button.textContent === label))); }
  private checkbox(host: HTMLElement, title: string, checked: boolean, action: () => void): HTMLInputElement {
    const label = document.createElement("label"); const input = document.createElement("input"); input.type = "checkbox"; input.checked = checked; input.onchange = action;
    label.append(input, title); host.append(label); return input;
  }

  attach(viewer: NativeViewer, onChange: () => void, geometry?: () => Geometry): void {
    this.viewer = viewer; this.currentGeometry = geometry || null;
    const nativeGui = viewer.guiManager.gui.domElement; this.nativeDetails.append(nativeGui);
    nativeGui.parentElement.style.position = "static";
    viewer.guiManager.gui.closed = false;
    viewer.tjs.scene.add(this.measurements); this.measurements.userData.chemMeasurement = true;
    const changed = () => { this.refreshSelection(); this.refreshLegend(); onChange(); };
    const selected = () => this.refreshSelection();
    this.stage.addEventListener("viewerUpdated", selected); this.cleanup.push(() => this.stage.removeEventListener("viewerUpdated", selected));
    this.stage.addEventListener("atomsUpdated", changed); this.cleanup.push(() => this.stage.removeEventListener("atomsUpdated", changed));
    // Map image instance IDs through WEAS's own imageAtomsList before touching
    // native selectedAtomsIndices. A displayed copy is never a new input site.
    const originalPick = viewer.selectionManager.pickSelection.bind(viewer.selectionManager);
    viewer.selectionManager.pickSelection = (event: MouseEvent) => {
      const manager = viewer.selectionManager;
      const rect = viewer.tjs.updateViewerRect();
      manager.raycaster.setFromCamera(new Vector2((event.clientX - rect.left) / rect.width * 2 - 1, -(event.clientY - rect.top) / rect.height * 2 + 1), viewer.tjs.camera);
      const hit = manager.raycaster.intersectObjects(viewer.tjs.scene.children, true).find((item: any) => item.object === viewer.avr.atomManager.meshes.image || item.object === viewer.avr.atomManager.meshes.atom);
      if (hit && (hit.object === viewer.avr.atomManager.meshes.image || hit.object === viewer.avr.atomManager.meshes.atom)) {
        const mapping = hit.object === viewer.avr.atomManager.meshes.image ? viewer.avr.imageAtomsList[hit.instanceId] : [hit.instanceId, [0, 0, 0]];
        if (!mapping) return;
        const site: ImageSite = { index: mapping[0], offset: [...mapping[1]] as Triple };
        const key = JSON.stringify(site); const old = this.selectedSites.findIndex(item => JSON.stringify(item) === key);
        if (old < 0) this.selectedSites.push(site); else this.selectedSites.splice(old, 1);
        viewer.avr.selectedAtomsIndices = [...new Set(this.selectedSites.map(item => item.index))];
      } else { originalPick(event); this.selectedSites.splice(0, this.selectedSites.length, ...viewer.avr.selectedAtomsIndices.map((index: number) => ({ index, offset: [0, 0, 0] }))); }
      this.refreshSelection();
    };
    this.cleanup.push(() => { viewer.selectionManager.pickSelection = originalPick; });
  }

  setSource(source: Structure, preserveView = false): void {
    this.source = source; this.candidateEditing = false;
    if (!preserveView) {
      this.selectedSites.length = 0; this.clearMeasurements();
      this.preset.value = source.pbc.some(Boolean) ? "crystal.v1" : "molecule.v1";
      this.applyPreset(this.preset.value);
    }
    const elements = [...new Set(source.symbols)]; this.polyCenter.replaceChildren();
    elements.forEach(element => { const option = document.createElement("option"); option.value = element; option.textContent = element; this.polyCenter.append(option); });
    this.polyhedron.hidden = !source.pbc.some(Boolean) || !this.viewer?.avr.polyhedraManager.settings.length;
    this.setCandidateEditing(false);
    this.refreshLegend(); this.refreshSelection();
  }
  private refreshLegend(): void {
    this.elementLegend.replaceChildren();
    const symbols: string[] = this.viewer?.avr.atoms.symbols || [], counts = new Map<string, number>();
    symbols.forEach(symbol => counts.set(symbol, (counts.get(symbol) || 0) + 1));
    counts.forEach((count, element) => {
      const label = document.createElement("span"), swatch = document.createElement("i");
      const color = this.viewer?.avr.atomManager.settings[element]?.color;
      swatch.style.background = color instanceof Color ? `#${color.getHexString()}` : new Color(color || "#8794a4").getStyle();
      label.append(swatch, `${element} ${count}`); this.elementLegend.append(label);
    });
    this.elementLegend.hidden = !this.viewer || !this.legend.checked;
  }
  setCandidateEditing(enabled: boolean): void {
    this.candidateEditing = enabled;
    this.editButtons.forEach(([button, operation]) => {
      const capability = this.source?.capabilities?.operations[operation]; button.disabled = !enabled && (!this.source?.editable || capability?.supported === false);
      button.title = button.disabled ? capability?.reason || this.source?.blockers.join(" · ") || "当前格式不支持此编辑" : enabled ? "编辑已采用候选的坐标；须显式另存新结构" : "编辑浏览器坐标草稿";
    });
    this.refreshSelection();
  }

  private nativeTransform(mode: string): void {
    if (!this.viewer) return;
    this.stage.focus(); this.viewer.eventHandlers.transformControls.enterMode(mode, this.viewer.eventHandlers.currentMousePosition);
  }
  applyPreset(preset: string): void {
    if (!this.viewer) return;
    const view = cameraView(this.viewer), avr = this.viewer.avr;
    const selected = [...avr.selectedAtomsIndices]; avr.selectedAtomsIndices = [];
    avr.bondManager.bondRadius = 0.05;
    avr.applyState({ modelStyle: 1, colorBy: "Element", colorType: "CPK", atomLabelType: "None", materialType: "Standard", atomScale: preset === "crystal.v1" ? 0.45 : 0.8 }, { redraw: "full" });
    this.labels.value = "None"; this.cell.checked = this.source?.pbc.some(Boolean) || false; this.axes.checked = this.cell.checked;
    avr.selectedAtomsIndices = selected;
    this.updateDisplay(); this.styleMaterials();
    if (preset === "coordination.v1") this.showPolyhedra();
    restoreCamera(this.viewer, view); this.viewer.tjs.render();
  }
  private styleMaterials(): void {
    if (!this.viewer) return;
    this.viewer.tjs.scene.traverse((object: any) => {
      for (const material of Array.isArray(object.material) ? object.material : object.material ? [object.material] : []) {
        if (material.isMeshStandardMaterial) { material.roughness = 0.45; material.metalness = 0.02; }
      }
    });
    const light = this.viewer.tjs.lights.AmbientLight?.light; if (light) light.intensity = 3;
  }
  updateDisplay(): void {
    if (!this.viewer) return;
    const view = cameraView(this.viewer), avr = this.viewer.avr;
    avr.applyState({ backgroundColor: this.background.value, atomLabelType: this.labels.value }, { redraw: "labels" });
    avr.cellManager.showCell = this.cell.checked; avr.cellManager.showAxes = this.axes.checked;
    this.viewer.guiManager.atomLegend && (this.viewer.guiManager.atomLegend.style.display = "none");
    this.elementLegend.hidden = !this.legend.checked;
    this.stage.style.background = this.background.value;
    this.stage.classList.toggle("wb-dark-stage", this.background.value === "#202734");
    restoreCamera(this.viewer, view); this.viewer.tjs.render();
  }

  refreshSelection(): void {
    if (!this.viewer || !this.source) return;
    const indices: number[] = this.viewer.avr.selectedAtomsIndices;
    const sites = this.selectedSites.filter(site => indices.includes(site.index));
    indices.forEach(index => { if (!sites.some(site => site.index === index)) sites.push({ index, offset: [0, 0, 0] }); });
    this.selectedSites.splice(0, this.selectedSites.length, ...sites);
    this.selection.replaceChildren();
    const geometry = this.currentGeometry?.();
    if (!sites.length) { this.selection.textContent = "未选择原子 · Shift 框选；点击周期副本会回指原站点。"; return; }
    sites.slice(0, 32).forEach(site => {
      const row = document.createElement("div"), atoms = this.viewer.avr.atoms;
      row.textContent = `${atoms.symbols[site.index]} #${site.index + 1} · [${atoms.positions[site.index].map((n: number) => n.toFixed(4)).join(", ")}] Å · offset [${site.offset}]`;
      const siteId = atoms.attributes.atom.chem_compute_site_id[site.index];
      row.title = siteId; this.selection.append(row);
      const constraint = (geometry?.constraints || this.source?.constraints)?.find(item => item.site_id === siteId);
      if (constraint) { const note = document.createElement("small"); note.textContent = `固定方向 ${constraint.mask.map((fixed, index) => fixed ? (constraint.basis === "fractional" ? "abc" : "xyz")[index] : "–").join("")} · ${constraint.basis === "fractional" ? "fractional 晶格分量" : "Cartesian 正交分量"}`; this.selection.append(note); }
      if (sites.length <= 4 && (this.candidateEditing || this.source?.editable && this.source.capabilities?.operations.coordinates?.supported !== false)) {
        const controls = document.createElement("div"); controls.className = "wb-coordinate-row";
        const inputs = atoms.positions[site.index].map((value: number, axis: number) => { const input = document.createElement("input"); input.type = "number"; input.step = "any"; input.value = String(value); input.setAttribute("aria-label", `站点 ${site.index + 1} ${"xyz"[axis]} Å`); controls.append(input); return input; });
        const apply = document.createElement("button"); apply.textContent = "应用坐标";
        apply.onclick = () => {
          const next = inputs.map((input: HTMLInputElement) => Number(input.value));
          if (!next.every(Number.isFinite)) { this.notify("坐标须为有限数值（Å）。", true); return; }
          const old = [...this.viewer.avr.selectedAtomsIndices]; this.viewer.avr.selectedAtomsIndices = [site.index];
          this.viewer.ops.transform.TranslateOperation({ vector: next.map((value: number, axis: number) => value - atoms.positions[site.index][axis]) });
          this.viewer.avr.selectedAtomsIndices = old;
        }; controls.append(apply); this.selection.append(controls);
      }
    });
    if (sites.length > 32) this.selection.append(`…共 ${sites.length} 项选择`);
  }

  private measure(): void {
    if (!this.viewer) return;
    const sites = this.selectedSites;
    if (!sites.some(site => site.offset.some(Boolean))) { this.viewer.avr.Measurement.measure(this.viewer.avr.selectedAtomsIndices); return; }
    if (sites.length < 2 || sites.length > 4) { this.notify("跨胞测量请选择 2–4 个显示站点。", true); return; }
    const atoms = this.viewer.avr.atoms;
    const positions = sites.map(site => {
      const result = new Vector3(...atoms.positions[site.index]);
      atoms.cell.forEach((row: Triple, axis: number) => result.addScaledVector(new Vector3(...row), site.offset[axis])); return result;
    });
    let value: string;
    if (positions.length === 2) value = `${positions[0].distanceTo(positions[1]).toFixed(4)} Å`;
    else if (positions.length === 3) value = `${positions[0].clone().sub(positions[1]).angleTo(positions[2].clone().sub(positions[1])) * 180 / Math.PI}°`;
    else {
      const b0 = positions[0].clone().sub(positions[1]), b1 = positions[2].clone().sub(positions[1]).normalize(), b2 = positions[3].clone().sub(positions[2]);
      const v = b0.addScaledVector(b1, -b0.dot(b1)), w = b2.addScaledVector(b1, -b2.dot(b1));
      value = `${(Math.atan2(b1.clone().cross(v).dot(w), v.dot(w)) * 180 / Math.PI).toFixed(3)}°`;
    }
    const line = new Line(new BufferGeometry().setFromPoints(positions), new LineBasicMaterial({ color: "#4c8ee8" }));
    const label = document.createElement("span"); label.className = "wb-measurement-label"; label.textContent = value;
    label.title = sites.map(site => `${atoms.attributes.atom.chem_compute_site_id[site.index]} + [${site.offset}]`).join(" → ");
    const object = new CSS2DObject(label); object.position.copy(positions.reduce((sum, p) => sum.add(p), new Vector3()).divideScalar(positions.length));
    this.measurements.add(line, object); this.viewer.tjs.render(); this.notify(`跨胞测量：${value} · ${sites.map(site => `#${site.index + 1}+[${site.offset}]`).join(" → ")}`);
  }
  private clearMeasurements(): void {
    this.measurements.traverse((object: any) => { object.geometry?.dispose(); object.material?.dispose(); object.element?.remove(); }); this.measurements.clear(); this.viewer?.tjs.render();
  }
  private showPolyhedra(): void {
    if (!this.viewer || !this.source) return;
    const cutoff = Number(this.polyDistance.value); if (!(cutoff > 0)) throw new Error("配位距离须大于零（Å）。");
    const center = this.polyCenter.value, neighbors = this.polyNeighbor.value.split(/[ ,]+/).filter(Boolean);
    const avr = this.viewer.avr, view = cameraView(this.viewer), selection = [...avr.selectedAtomsIndices];
    // Bond settings are only a display neighbour graph, never an engine input.
    for (const [key, setting] of Object.entries(avr.bondManager.settings) as [string, any][]) {
      if (key.split("-").includes(center)) setting.max = neighbors.length && !neighbors.some(element => key.split("-").includes(element)) ? 0 : cutoff;
    }
    avr.selectedAtomsIndices = avr.atoms.symbols.map((symbol: string, index: number) => symbol === center ? index : -1).filter((index: number) => index >= 0);
    avr.modelStyle = 2; avr.selectedAtomsIndices = selection;
    avr.drawModels(); this.styleMaterials();
    const mesh = avr.polyhedraManager.mesh;
    if (mesh?.material) { mesh.material.transparent = true; mesh.material.opacity = Number(this.polyOpacity.value); mesh.material.depthWrite = false; }
    this.polyNote.textContent = mesh?.geometry?.attributes.position?.count ? `中心 ${center} · 邻居 ${neighbors.join(", ") || "原生允许元素"} · ≤${cutoff} Å · 仅显示邻接` : "当前元素/距离下没有可构建的配位多面体；请核查中心及邻居。";
    restoreCamera(this.viewer, view); this.viewer.tjs.render();
  }

  viewConfig(): ViewConfig {
    if (!this.viewer || !this.source) throw new Error("尚未加载结构。");
    const rect = this.stage.getBoundingClientRect();
    const species = Object.fromEntries(Object.entries(this.viewer.avr.atomManager.settings).map(([symbol, setting]: [string, any]) => [symbol, { color: `#${new Color(setting.color).getHexString()}`, radius: setting.radius }]));
    return { schema_version: "chem_compute.structure_view.v1", source_sha256: this.source.source_sha256, preset: this.preset.value, background: this.background.value, camera: cameraView(this.viewer), labels: this.labels.value, cell: this.cell.checked, axes: this.axes.checked, legend: this.legend.checked, boundary: this.viewer.avr.boundary.map((row: number[]) => [...row]), image: { ...this.imageSize, ...(this.lastImageOptions || {}) }, viewport: { width: rect.width, height: rect.height, dpr: window.devicePixelRatio }, display: { atom_scale: this.viewer.avr.atomScale, bond_radius: this.viewer.avr.bondManager.bondRadius, species } };
  }
  private exportView(): void { download(new Blob([JSON.stringify(this.viewConfig(), null, 2)], { type: "application/json" }), "structure-view.json"); }
  importView(config: ViewConfig): void {
    if (!this.viewer || !this.source) return;
    if (config.schema_version !== "chem_compute.structure_view.v1" || (config as any).atoms || (config as any).state) throw new Error("仅接受纯视图配置，不接受包含 atoms 的 WEAS 状态。");
    if (config.source_sha256 !== this.source.source_sha256) throw new Error("视图配置的 source hash 与当前来源不一致。");
    if (!["molecule.v1", "crystal.v1", "coordination.v1"].includes(config.preset) || !/^#[0-9a-f]{6}$/i.test(config.background) || !["None", "Symbol", "Index"].includes(config.labels)) throw new Error("视图配置字段无效。");
    if (!config.camera || ![config.camera.position, config.camera.target, config.camera.up].every(row => Array.isArray(row) && row.length === 3) || !Array.isArray(config.boundary) || config.boundary.length !== 3 || !config.boundary.every(row => Array.isArray(row) && row.length === 2)) throw new Error("视图配置的相机或周期范围维度无效。");
    if (config.camera.orthographic && (config.camera.orthographic.length !== 4 || config.camera.orthographic[0] >= config.camera.orthographic[1] || config.camera.orthographic[3] >= config.camera.orthographic[2])) throw new Error("视图配置的正交视窗无效。");
    const numbers = [...config.camera.position, ...config.camera.target, ...config.camera.up, config.camera.zoom, config.camera.fov, ...(config.camera.orthographic || []), ...config.boundary.flat()];
    const boundaryCopies = config.boundary.reduce((product, row) => product * (row[1] - row[0]), this.viewer.avr.atoms.symbols.length);
    if (!numbers.every(Number.isFinite) || config.camera.zoom <= 0 || config.camera.fov <= 0 || config.camera.fov >= 180 || !["Orthographic", "Perspective"].includes(config.camera.type) || config.boundary.some(row => row[0] < -2.0011 || row[1] > 3.0011 || row[0] >= row[1]) || boundaryCopies > 150000) throw new Error("视图配置的相机或周期范围无效，或显示副本超过 150000 上限。");
    if (config.image && ![config.image.width, config.image.height].every(value => Number.isInteger(value) && value >= 64 && value <= 8192)) throw new Error("视图配置的 PNG 尺寸须为 64–8192 整数像素。");
    if (config.image && ["transparent", "cell", "axes", "labels", "measurements", "legend"].some(key => key in config.image! && typeof (config.image as any)[key] !== "boolean")) throw new Error("视图配置的 PNG 图层选项无效。");
    if (config.display && (!Number.isFinite(config.display.atom_scale) || config.display.atom_scale <= 0 || config.display.atom_scale > 5 || typeof config.display.species !== "object" || Object.entries(config.display.species).some(([symbol, value]) => !(symbol in this.viewer.avr.atomManager.settings) || !/^#[0-9a-f]{6}$/i.test(value.color) || !Number.isFinite(value.radius) || value.radius <= 0 || value.radius > 20))) throw new Error("视图配置的显示尺度、元素颜色或显示半径无效。");
    if (config.display?.bond_radius !== undefined && (!Number.isFinite(config.display.bond_radius) || config.display.bond_radius <= 0 || config.display.bond_radius > 2)) throw new Error("视图配置的显示键半径无效。");
    this.preset.value = config.preset; this.applyPreset(config.preset);
    this.background.value = config.background; this.labels.value = config.labels; this.cell.checked = config.cell; this.axes.checked = config.axes; this.legend.checked = config.legend;
    if (config.display) {
      const avr = this.viewer.avr, selected = [...avr.selectedAtomsIndices]; avr.selectedAtomsIndices = [];
      if (config.display.bond_radius !== undefined) avr.bondManager.bondRadius = config.display.bond_radius;
      avr.applyState({ atomScale: config.display.atom_scale }, { redraw: "none" });
      const settings = avr.atomManager.toPlainSettings();
      for (const [symbol, value] of Object.entries(config.display.species)) settings[symbol] = { ...settings[symbol], color: value.color, radius: value.radius };
      avr.atomManager.setSettings(settings); avr.selectedAtomsIndices = selected; this.styleMaterials(); this.refreshLegend();
    }
    this.viewer.avr.boundary = config.boundary; this.updateDisplay(); restoreCamera(this.viewer, config.camera); this.viewer.tjs.render();
    if (config.image) { this.imageSize = { width: config.image.width, height: config.image.height }; this.lastImageOptions = { width: config.image.width, height: config.image.height, transparent: config.image.transparent ?? false, cell: config.image.cell ?? this.cell.checked, axes: config.image.axes ?? this.axes.checked, labels: config.image.labels ?? true, measurements: config.image.measurements ?? true, legend: config.image.legend ?? this.legend.checked }; }
  }
  private exportDialog(): void {
    if (!this.viewer) return;
    const dialog = document.createElement("dialog"); dialog.className = "wb-export-dialog";
    const heading = document.createElement("h3"); heading.textContent = "导出结构 PNG";
    const width = document.createElement("input"), height = document.createElement("input");
    [width, height].forEach(input => { input.type = "number"; input.min = "64"; input.max = "8192"; }); width.value = String(this.imageSize.width); height.value = String(this.imageSize.height); width.setAttribute("aria-label", "PNG 宽度"); height.setAttribute("aria-label", "PNG 高度");
    const options = document.createElement("div"); options.className = "wb-export-options";
    const previous = this.lastImageOptions;
    const transparent = this.checkbox(options, "透明背景", previous?.transparent ?? false, () => {}), cell = this.checkbox(options, "包含晶胞", previous?.cell ?? this.cell.checked, () => {}), axes = this.checkbox(options, "包含晶轴", previous?.axes ?? this.axes.checked, () => {}), labels = this.checkbox(options, "包含原子标签", previous?.labels ?? true, () => {}), measurements = this.checkbox(options, "包含测量", previous?.measurements ?? true, () => {}), legend = this.checkbox(options, "包含图例", previous?.legend ?? this.legend.checked, () => {});
    const submit = document.createElement("button"); submit.textContent = "下载 PNG";
    submit.onclick = () => {
      submit.disabled = true;
      const imageOptions = { width: Number(width.value), height: Number(height.value), transparent: transparent.checked, cell: cell.checked, axes: axes.checked, labels: labels.checked, measurements: measurements.checked, legend: legend.checked };
      void exportPng(this.viewer, imageOptions).then(blob => { this.imageSize = { width: imageOptions.width, height: imageOptions.height }; this.lastImageOptions = imageOptions; download(blob, this.source!.path.split("/").pop() + ".png"); dialog.close(); }).catch(error => this.notify(String(error), true)).finally(() => { submit.disabled = false; });
    };
    const close = document.createElement("button"); close.textContent = "取消"; close.onclick = () => dialog.close();
    dialog.append(heading, width, " × ", height, " px", options, submit, close); document.body.append(dialog); dialog.onclose = () => dialog.remove(); dialog.showModal();
  }
  dispose(): void { this.cleanup.splice(0).forEach(release => release()); this.clearMeasurements(); this.measurements.removeFromParent(); this.viewer = null; this.source = null; }
}
