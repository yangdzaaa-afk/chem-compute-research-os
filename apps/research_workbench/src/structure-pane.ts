import { Atoms, WEAS } from "weas";
import { Dialog, InputDialog, showDialog } from "@jupyterlab/apputils";
import { Matrix3, Vector3 } from "three";
import { WorkbenchApi, errorText } from "./api";
import { StructureControls } from "./structure-controls";
import { cameraView, captureNativeListeners, fitVisible, Geometry, restoreCamera, Structure, Triple } from "./structure-visuals";
import { CandidatePreview, CandidateStep, StructureModeling } from "./structure-modeling";
import { StructureFields } from "./structure-fields";
type NativeAtoms = Atoms & { copy(): NativeAtoms };

const siteAttribute = "chem_compute_site_id";
const geometryIdentity = (geometry: Geometry) => JSON.stringify(geometry);

/** WEAS is the native interactive editor. Scientific I/O always uses the API. */
export class StructurePane {
  private viewer: WEAS | null = null;
  private source: Structure | null = null;
  private baseGeometry = "";
  private sequence = 0;
  private external = false;
  private readonly aliases = new Map<string, string>();
  private readonly stage = document.createElement("div");
  private readonly status = document.createElement("p");
  private readonly metadata = document.createElement("pre");
  private readonly saveButton = document.createElement("button");
  private readonly cellInputs: HTMLInputElement[] = [];
  private readonly pbcInputs: HTMLInputElement[] = [];
  private readonly latticeMode = document.createElement("select");
  private readonly controls: StructureControls;
  private releaseListeners: (() => void) | null = null;
  private readonly viewerListeners: (() => void)[] = [];
  private readonly modeling: StructureModeling;
  private readonly fields: StructureFields;
  private candidate: { initial_geometry: Geometry; steps: CandidateStep[]; accepted_geometry: string } | null = null;
  private draftConstraints: Geometry["constraints"];
  private draftSiteProperties: Geometry["site_properties"] = {};

  constructor(
    readonly host: HTMLElement,
    readonly api: WorkbenchApi,
    readonly notify: (text: string, error?: boolean) => void,
    readonly chooseFile: () => void = () => notify("请先进入“项目文件”选择结构文件。")
  ) {
    host.classList.add("wb-structure-pane");
    const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar wb-structure-header";
    this.saveButton.textContent = "保存结构"; this.saveButton.disabled = true;
    this.saveButton.onclick = () => void this.save().catch(error => notify(errorText(error), true));
    const saveAs = document.createElement("button"); saveAs.textContent = "另存为";
    saveAs.onclick = () => void this.save(true).catch(error => notify(errorText(error), true));
    const reload = document.createElement("button"); reload.textContent = "重新读取结构";
    reload.onclick = () => { if (this.source) void this.open(this.source.path); };
    const choose = document.createElement("button"); choose.textContent = "选择结构文件";
    choose.title = "从当前项目文件中选择 POSCAR、CIF、XYZ、GRO 或 Gaussian 结构文件";
    choose.onclick = () => this.chooseFile();
    toolbar.append(choose, this.saveButton, saveAs, reload);
    const release = document.createElement("button"); release.textContent = "释放三维资源";
    release.onclick = () => void (async () => {
      if (this.dirty) {
        const result = await showDialog({ title: "释放三维资源", body: "当前有未保存结构草稿。释放会丢弃草稿；可取消后先保存。", buttons: [Dialog.cancelButton(), Dialog.warnButton({ label: "丢弃草稿并释放" })] });
        if (!result.button.accept) return;
      }
      this.dispose(); this.notify("三维资源已释放；重新打开结构可继续。");
    })(); toolbar.append(release);
    this.status.className = "wb-input-status"; this.status.textContent = "尚未加载结构。点击“选择结构文件”开始。";
    this.stage.className = "wb-weas-stage";
    this.stage.setAttribute("aria-label", "WEAS 原生结构编辑器");
    // Native dat.gui "Adjust Last Operation" updates the geometry without an
    // atomsUpdated event in WEAS 0.2.10. Observe its input/change seam after the
    // upstream handler; camera/color changes still compare equal geometries.
    for (const event of ["input", "change"]) this.stage.addEventListener(event, () => queueMicrotask(() => this.renderStatus()));
    const details = document.createElement("details");
    const summary = document.createElement("summary"); summary.textContent = "晶胞、PBC 和结构来源";
    const cell = document.createElement("div"); cell.className = "wb-cell-grid";
    for (let row = 0; row < 3; row++) for (let col = 0; col < 3; col++) {
      const input = document.createElement("input"); input.type = "number"; input.step = "any";
      input.setAttribute("aria-label", `cell-${row + 1}-${col + 1} (Å)`); this.cellInputs.push(input); cell.append(input);
    }
    for (let axis = 0; axis < 3; axis++) {
      const label = document.createElement("label"); label.textContent = `PBC ${"abc"[axis]} `;
      const input = document.createElement("input"); input.type = "checkbox"; this.pbcInputs.push(input); label.append(input); cell.append(label);
    }
    for (const [value, label] of [["cartesian", "保持 Cartesian 坐标 (Å)"], ["fractional", "保持 fractional 坐标"]]) {
      const option = document.createElement("option"); option.value = value; option.textContent = label; this.latticeMode.append(option);
    }
    const apply = document.createElement("button"); apply.textContent = "将晶胞/PBC应用到草稿";
    apply.onclick = () => { try { this.applyCell(); } catch (error) { notify(errorText(error), true); } };
    details.append(summary, cell, this.latticeMode, apply);
    const sourceDetails = document.createElement("details"); const sourceSummary = document.createElement("summary"); sourceSummary.textContent = "来源与格式能力"; sourceDetails.append(sourceSummary, this.metadata);
    const help = document.createElement("p"); help.className = "wb-help";
    help.textContent = "WEAS 原生操作：聚焦视图后 Ctrl+F 搜索操作，G 移动、R 旋转；原子数量和元素变化通过构建候选预览。原生 Undo/Redo 只修改浏览器草稿。视角、颜色、周期显示范围不改变输入。项目读写使用后端科学解析器。";
    this.controls = new StructureControls(this.stage, notify);
    this.modeling = new StructureModeling(api, () => this.geometry(), () => this.viewer?.avr.selectedAtomsIndices.map(index => this.geometry().site_ids[index]) || [], preview => this.acceptCandidate(preview), notify);
    this.fields = new StructureFields(api, notify);
    const workspace = document.createElement("div"); workspace.className = "wb-structure-workspace";
    const viewport = document.createElement("div"); viewport.className = "wb-structure-viewport"; viewport.append(this.stage, this.controls.loading);
    this.controls.sidebar.append(details, this.modeling.node, this.fields.node, sourceDetails, help);
    workspace.append(viewport, this.controls.sidebar);
    host.append(toolbar, this.controls.toolbar, this.status, workspace);
  }

  get dirty(): boolean {
    return !!this.source && !!this.viewer && geometryIdentity(this.geometry()) !== this.baseGeometry;
  }

  get path(): string | null { return this.source?.path ?? null; }
  get sourceHash(): string | null { return this.source?.source_sha256 ?? null; }
  get needsRefresh(): boolean { return this.external || !!this.source && !this.viewer; }

  async open(path: string): Promise<void> {
    if (this.dirty) {
      const result = await showDialog({ title: "切换结构来源", body: "当前结构有未保存几何草稿。切换或重新读取将重建该来源的 Undo/Redo 栈。", buttons: [Dialog.cancelButton(), Dialog.warnButton({ label: "丢弃结构草稿并读取" })] });
      if (!result.button.accept) return;
    }
    const sequence = ++this.sequence;
    this.controls.loading.hidden = false; this.controls.loading.textContent = "读取权威结构与格式能力…";
    try {
      const source = await this.api.get<Structure>("structures", path);
      if (sequence !== this.sequence) return;
      if (!source.symbols.length || source.metadata?.is_ordered === false || source.metadata?.partial_occupancy) {
        this.dispose(); this.source = source; this.candidate = null; this.external = false; this.aliases.clear();
        this.controls.setSource(source); this.modeling.setSource(source);
        const unavailable = document.createElement("p"); unavailable.className = "wb-structure-unavailable";
        unavailable.textContent = "此来源没有可显示的有序真实站点。无序或部分占据结构须先明确处理占据与构型；原文件、占据信息和格式能力可在右侧查看。"; this.stage.replaceChildren(unavailable);
        this.stage.dataset.atomCount = "0"; this.controls.loading.hidden = true; this.renderStatus(); return;
      }
      this.source = source; this.draftConstraints = source.constraints || []; this.draftSiteProperties = source.site_properties || source.metadata?.site_properties || {}; this.candidate = null; this.external = false; this.aliases.clear();
      const atoms = new Atoms({ symbols: source.symbols, positions: source.positions, cell: source.cell, pbc: source.pbc, attributes: { atom: { [siteAttribute]: source.site_ids } } });
      if (!this.viewer) {
        const native = captureNativeListeners(() => new WEAS({
          domElement: this.stage, atoms: [atoms],
          viewerConfig: { atomLabelType: "None", autoResetCameraOnAtomsUpdate: false, modelStyle: source.symbols.length >= 10000 ? 0 : 1 },
          guiConfig: { buttons: { import: false, export: false } }
        }), this.stage);
        this.viewer = native.value; this.releaseListeners = native.release;
        // The native camera-type setter creates fresh OrbitControls without
        // releasing the previous controls or their document key listener.
        const tjs = this.viewer.tjs, descriptor = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(tjs), "cameraType")!;
        let releaseCameraListeners = () => {};
        Object.defineProperty(tjs, "cameraType", {
          get: () => descriptor.get!.call(tjs),
          set: (value: string) => {
            if (value === descriptor.get!.call(tjs)) return;
            tjs.controls?.dispose(); releaseCameraListeners();
            const created = captureNativeListeners(() => descriptor.set!.call(tjs, value), this.stage);
            releaseCameraListeners = created.release;
          }
        });
        this.viewerListeners.push(() => releaseCameraListeners());
        // Native cell.clear removes its coordinate group without disposing its
        // geometries/materials. Dispose that detached layer on redraw as well.
        const cellManager = this.viewer.avr.cellManager as any;
        const clearCell = cellManager.clear.bind(cellManager);
        cellManager.clear = () => {
          cellManager.cellVectors?.traverse((object: any) => {
            object.geometry?.dispose();
            for (const material of Array.isArray(object.material) ? object.material : object.material ? [object.material] : []) { material.map?.dispose(); material.dispose(); }
            object.element?.remove();
          });
          clearCell();
        };
        this.controls.attach(this.viewer, () => this.renderStatus(), () => this.geometry());
        this.fields.attach(this.viewer);
        const execute = this.viewer.ops.execute.bind(this.viewer.ops);
        this.viewer.ops.execute = (operation: any, perform = true) => {
          const name = operation.constructor.name;
          const kind = /AddAtom|Delete|Copy/.test(name) ? "atom_count" : /Replace/.test(name) ? "elements" : /Translate|Rotate|Scale/.test(name) ? "coordinates" : null;
          const capability = kind && this.source?.capabilities?.operations[kind];
          if (kind === "atom_count" || kind === "elements") {
            this.notify("新增、删除和元素替换须在“构建候选”中预览并采用，以保留站点映射和原始来源。", true); return;
          }
          if (kind && !this.candidate && (!this.source?.editable || capability && !capability.supported)) {
            this.notify((capability && capability.reason) || "此原格式不支持该编辑，请使用新候选预览并显式另存。", true); return;
          }
          execute(operation, perform);
        };
        const keydown = (event: KeyboardEvent) => {
          if ((event.target as HTMLElement).closest("input,textarea,select,[contenteditable=true]")) { event.stopImmediatePropagation(); return; }
          const kind = ["g", "r", "s"].includes(event.key) ? "coordinates" : ["x", "Delete", "d"].includes(event.key) ? "atom_count" : event.key === "c" ? "elements" : null;
          const capability = kind && this.source?.capabilities?.operations[kind];
          if (kind && (kind !== "coordinates" || !this.candidate && (!this.source?.editable || capability && !capability.supported))) { event.preventDefault(); event.stopImmediatePropagation(); this.notify(kind === "coordinates" ? (capability && capability.reason) || "此格式不支持该操作；可在候选构建中预览。" : "新增、删除和元素替换须在“构建候选”中预览并采用。", true); }
        };
        this.stage.addEventListener("keydown", keydown, true); this.viewerListeners.push(() => this.stage.removeEventListener("keydown", keydown, true));
        // WEAS 0.2.10 rebuilds dat.gui controls synchronously from an input's
        // own onChange callback. Removing that focused input triggers a nested
        // blur/change and dat.gui removes the same DOM node twice. Keep its
        // operation/redo semantics, and refresh its native controls after the
        // user leaves the adjust panel instead of during the input handler.
        const viewer = this.viewer;
        let pendingAdjust = false;
        viewer.ops.onOperationAdjusted = (operation: unknown) => {
          if (viewer.ops.undoStack.at(-1) !== operation) return;
          viewer.ops.redoStack = [];
          pendingAdjust = true; this.renderStatus();
          requestAnimationFrame(() => {
            if (pendingAdjust && !viewer.ops.guiContainer.contains(document.activeElement)) {
              pendingAdjust = false; viewer.ops.updateAdjustLastOperationGUI();
            }
          });
        };
        viewer.ops.guiContainer.addEventListener("focusout", () => {
          setTimeout(() => {
            if (pendingAdjust && !viewer.ops.guiContainer.contains(document.activeElement)) {
              pendingAdjust = false; viewer.ops.updateAdjustLastOperationGUI();
            }
          }, 0);
        });
        // File import/export operations use WEAS's deliberately lightweight
        // parsers/writers. Keep all native geometry/view UI, but route file I/O
        // through the authoritative project API instead of these two entries.
        const search = this.viewer.ops.operationSearchManager;
        search.operations = search.operations.filter((op: { name: string }) => !["ImportStructureOperation", "ExportStructureOperation"].includes(op.name));
        search.updateSearchResults("");
        const updated = () => this.renderStatus();
        this.stage.addEventListener("atomsUpdated", updated); this.viewerListeners.push(() => this.stage.removeEventListener("atomsUpdated", updated));
      } else this.viewer.avr.atoms = atoms;
      this.viewer.ops.undoStack = [];
      this.viewer.ops.redoStack = [];
      this.viewer.ops.hideGUI();
      this.baseGeometry = geometryIdentity(this.geometry());
      this.controls.setSource(source);
      this.modeling.setSource(source);
      this.fields.clear();
      this.stage.dataset.atomCount = String(source.symbols.length);
      this.refreshCell(); this.renderStatus(); this.resize(); fitVisible(this.viewer);
    } catch (error) {
      if (sequence !== this.sequence) return;
      const message = errorText(error);
      this.status.textContent = `结构读取失败 · ${message}`;
      this.notify(message, true);
    }
    finally { if (sequence === this.sequence) this.controls.loading.hidden = true; }
  }

  private geometry(): Geometry {
    if (!this.viewer) throw new Error("尚未加载结构。");
    const atoms = this.viewer.avr.atoms;
    const previous: unknown[] = atoms.attributes.atom?.[siteAttribute] || [];
    const seen = new Set<string>();
    const ids = atoms.symbols.map((_symbol, index) => {
      let id = typeof previous[index] === "string" ? previous[index] as string : `new:${crypto.randomUUID()}`;
      id = this.aliases.get(id) ?? id;
      if (seen.has(id)) id = `new:${crypto.randomUUID()}`;
      seen.add(id); return id;
    });
    atoms.attributes.atom[siteAttribute] = ids;
    return {
      symbols: atoms.symbols.map(symbol => {
        const specie = atoms.species[symbol] as unknown as { element?: string };
        return specie?.element || symbol;
      }),
      positions: atoms.positions.map(position => [...position] as Triple),
      cell: atoms.cell.map(row => [...row] as Triple), pbc: [...atoms.pbc], site_ids: ids,
      constraints: (this.draftConstraints || []).map(item => ({ ...item, site_id: this.aliases.get(item.site_id) ?? item.site_id })).filter(item => seen.has(item.site_id)),
      site_properties: this.draftSiteProperties || {}
    };
  }

  private renderStatus(): void {
    if (!this.source) return;
    this.fields.geometryChanged();
    this.saveButton.disabled = !this.viewer || !this.dirty || !this.candidate && (!this.source.editable || this.source.writable === false || this.source.capabilities?.save_in_place?.supported === false);
    this.saveButton.textContent = this.candidate ? "另存候选结构" : "保存结构";
    this.status.textContent = `${this.source.path} · ${this.dirty ? "未保存结构草稿" : "已保存 · 待检查"}${this.external ? " · 磁盘已被外部修改，保存将核对冲突" : ""} · ${this.viewer ? `${this.viewer.avr.atoms.symbols.length} 个真实站点` : "未建立可显示的有序站点模型"}`;
    this.stage.dataset.dirty = String(this.dirty);
    this.stage.dataset.atomCount = String(this.viewer?.avr.atoms.symbols.length || 0);
    const geometry = this.viewer ? this.geometry() : this.source;
    this.metadata.textContent = JSON.stringify({ format: this.source.format, engine: this.source.engine, atoms: geometry.symbols.length, source_sha256: this.source.source_sha256, coordinates: "cartesian", length_unit: "angstrom", pbc: geometry.pbc, editable: this.source.editable, capabilities: this.source.capabilities, constraints: geometry.constraints, site_properties: geometry.site_properties, blockers: this.source.blockers, metadata: this.source.metadata }, null, 2);
  }

  private refreshCell(): void {
    if (!this.viewer) return;
    this.viewer.avr.atoms.cell.flat().forEach((value, index) => { this.cellInputs[index].value = String(value); });
    this.viewer.avr.atoms.pbc.forEach((value, index) => { this.pbcInputs[index].checked = value; });
    const enabled = !!this.candidate || this.source?.editable && this.source?.capabilities?.operations.cell?.supported !== false;
    this.cellInputs.forEach(input => { input.disabled = !enabled; }); this.pbcInputs.forEach(input => { input.disabled = !enabled; });
  }

  private applyCell(): void {
    if (!this.viewer || !this.candidate && (!this.source?.editable || this.source.capabilities?.operations.cell?.supported === false)) throw new Error(this.source?.capabilities?.operations.cell?.reason || "此结构不可编辑；请查看后端 blocker 或编辑原文。");
    const cell = [0, 1, 2].map(row => this.cellInputs.slice(row * 3, row * 3 + 3).map(input => Number(input.value)) as Triple);
    if (!cell.flat().every(Number.isFinite)) throw new Error("晶胞必须是有限数值。");
    const pbc = this.pbcInputs.map(input => input.checked);
    const before = (this.viewer.avr.atoms as NativeAtoms).copy();
    const after = before.copy();
    if (this.latticeMode.value === "fractional") {
      const basis = new Matrix3().set(...before.cell.flat() as [number, number, number, number, number, number, number, number, number]).transpose();
      if (Math.abs(basis.determinant()) < 1e-12) throw new Error("原晶胞不可逆，不能保持 fractional 坐标。");
      const inverse = basis.clone().invert();
      const next = new Matrix3().set(...cell.flat() as [number, number, number, number, number, number, number, number, number]).transpose();
      after.positions = before.positions.map((position: Triple) => new Vector3(...position).applyMatrix3(inverse).applyMatrix3(next).toArray() as Triple);
    }
    // Atoms' runtime method supports both this documented positional form and
    // the upstream object form; scientific serialization is never done here.
    after.setCell(cell); after.setPBC(pbc);
    const viewer = this.viewer;
    viewer.ops.execute({
      affectsAtoms: true, execute: () => { viewer.avr.atoms = after.copy(); },
      redo: () => { viewer.avr.atoms = after.copy(); },
      undo: () => { viewer.avr.atoms = before.copy(); }, supportsAdjustGUI: () => false
    });
    this.renderStatus();
  }

  private acceptCandidate(preview: CandidatePreview): void {
    if (!this.viewer || !this.source) return;
    const viewer = this.viewer, before = (viewer.avr.atoms as NativeAtoms).copy();
    const beforeConstraints = this.draftConstraints, beforeProperties = this.draftSiteProperties, beforeCandidate = this.candidate;
    const current = this.geometry();
    const intermediateEdits: CandidateStep[] = beforeCandidate && geometryIdentity(current) !== beforeCandidate.accepted_geometry ? [{ operation: "coordinate_cell_edit", parameters: { geometry: current } }] : [];
    const nextCandidate = {
      initial_geometry: beforeCandidate?.initial_geometry || current,
      steps: [...(beforeCandidate?.steps || []), ...intermediateEdits, { operation: preview.lineage.operation, parameters: preview.lineage.parameters }],
      accepted_geometry: geometryIdentity(preview.geometry)
    };
    const after = new Atoms({ symbols: preview.geometry.symbols, positions: preview.geometry.positions, cell: preview.geometry.cell, pbc: preview.geometry.pbc, attributes: { atom: { [siteAttribute]: preview.geometry.site_ids } } });
    const camera = cameraView(viewer);
    const update = () => { this.controls.setCandidateEditing(!!this.candidate); restoreCamera(viewer, camera); this.refreshCell(); this.renderStatus(); };
    const apply = () => { viewer.avr.atoms = (after as NativeAtoms).copy(); this.draftConstraints = preview.geometry.constraints || []; this.draftSiteProperties = preview.geometry.site_properties || {}; this.candidate = nextCandidate; nextCandidate.accepted_geometry = geometryIdentity(this.geometry()); update(); };
    viewer.ops.execute({ affectsAtoms: true, execute: apply, redo: apply, undo: () => { viewer.avr.atoms = before.copy(); this.draftConstraints = beforeConstraints; this.draftSiteProperties = beforeProperties; this.candidate = beforeCandidate; update(); }, supportsAdjustGUI: () => false });
    this.notify(`已采用候选草稿 · ${preview.geometry.symbols.length} 个站点 · 需另存新文件${preview.requires_regeneration?.length ? " · 待重配：" + preview.requires_regeneration.join("、") : ""}`);
  }

  async save(asNew = false): Promise<void> {
    if (!this.source || !this.viewer) return;
    if ((!this.source.editable || this.source.writable === false || this.source.capabilities?.save_in_place?.supported === false) && !asNew && !this.candidate) throw new Error(this.source.blockers.join(" · ") || "此来源不可原位保存，请另存支持的候选格式。");
    let target: string | undefined, targetFormat: string | undefined, acknowledgedLosses: string[] = [];
    if (!this.candidate && (this.geometry().symbols.length !== this.source.symbols.length || this.geometry().symbols.some((symbol, index) => symbol !== this.source!.symbols[index]))) throw new Error("当前草稿的站点数或元素与来源不同，请基于当前来源重新构建候选并另存；撤销栈中的历史仍保留在浏览器中。");
    asNew = asNew || !!this.candidate;
    if (asNew) {
      const formats = this.source.capabilities?.save_formats || [];
      if (formats.length) {
        if (!formats.some(format => format.supported)) throw new Error("此来源没有可用的目标写入格式：" + [...new Set(formats.map(format => format.reason).filter(Boolean))].join(" · "));
        const selected = await InputDialog.getItem({ title: "选择目标科学格式", items: formats.filter(format => format.supported).map(format => format.format), current: 0 });
        if (!selected.button.accept || !selected.value) return;
        targetFormat = selected.value;
        const converted = await this.api.request<{ structure: Structure; conversion_losses: (string | { code: string })[]; requires_regeneration: string[] }>(this.api.url("structures", this.source.path) + "/convert", "POST", { base_sha256: this.source.source_sha256, geometry: this.geometry(), target_format: targetFormat, ...(this.candidate ? { candidate: { initial_geometry: this.candidate.initial_geometry, steps: this.candidate.steps, final_edit: true } } : {}) });
        const result = await showDialog({ title: "核对目标格式与转换损失", body: JSON.stringify({ target_format: targetFormat, conversion_losses: converted.conversion_losses, requires_regeneration: converted.requires_regeneration }, null, 2), buttons: [Dialog.cancelButton(), Dialog.okButton({ label: "确认格式与列明损失" })] });
        if (!result.button.accept) return;
        acknowledgedLosses = (converted.conversion_losses || []).map(loss => typeof loss === "string" ? loss : loss.code);
      }
      const suffix = targetFormat ? ({ vasp: "vasp", gaussian: "gjf", gromacs: "gro", xyz: "xyz", extxyz: "extxyz", cif: "cif" } as Record<string, string>)[targetFormat] || targetFormat : "xyz";
      const result = await InputDialog.getText({ title: "另存结构到项目相对路径", text: `${this.source.path}.candidate.${suffix}` });
      if (!result.button.accept || !result.value) return;
      target = result.value;
    }
    const geometry = this.geometry();
    if (!asNew && geometryIdentity(geometry) === this.baseGeometry) return;
    const sequence = this.sequence;
    let receipt: Structure & { structure?: Structure; recording_status?: string; external_change_detected?: boolean; requires_regeneration?: string[]; warnings?: string[] };
    // Keep the exact candidate/property snapshot stable during its brief PUT.
    // Other project files and external agents remain independent; the API's
    // conditional hash still detects disk changes.
    this.host.inert = true; this.status.textContent += " · 正在保存此结构版本…";
    try {
      receipt = await this.api.request(this.api.url("structures", this.source.path), "PUT", { base_sha256: this.source.source_sha256, geometry, ...(target ? { save_as: target } : {}), ...(targetFormat ? { target_format: targetFormat, acknowledged_losses: acknowledgedLosses } : {}), ...(this.candidate ? { candidate: { initial_geometry: this.candidate.initial_geometry, steps: this.candidate.steps, final_edit: true } } : {}) });
    } finally { this.host.inert = false; if (sequence === this.sequence) this.renderStatus(); }
    const saved = receipt.structure ?? receipt;
    if (sequence !== this.sequence) return;
    const draftUnchanged = geometryIdentity(this.geometry()) === geometryIdentity(geometry);
    const mapping = saved.metadata?.site_id_mapping as Record<string, string> | undefined;
    geometry.site_ids.forEach((id, index) => {
      const newId = mapping?.[id] ?? saved.site_ids[index];
      if (newId && newId !== id) {
        for (const [historicalId, currentId] of this.aliases) if (currentId === id) this.aliases.set(historicalId, newId);
        this.aliases.set(id, newId);
        this.aliases.delete(newId);
      }
    });
    if (draftUnchanged) {
      const atoms = this.viewer.avr.atoms;
      atoms.positions = saved.positions.map(position => [...position] as Triple);
      atoms.cell = saved.cell.map(row => [...row] as Triple);
      atoms.pbc = [...saved.pbc];
      atoms.attributes.atom[siteAttribute] = [...saved.site_ids];
    }
    this.source = saved;
    this.draftConstraints = saved.constraints || []; this.draftSiteProperties = saved.site_properties || saved.metadata?.site_properties || {}; this.candidate = null;
    this.baseGeometry = geometryIdentity({ symbols: saved.symbols, positions: saved.positions, cell: saved.cell, pbc: saved.pbc, site_ids: saved.site_ids, constraints: this.draftConstraints, site_properties: this.draftSiteProperties });
    this.controls.setSource(saved, true); this.modeling.setSource(saved); this.refreshCell();
    this.external = false; this.renderStatus();
    this.notify(`${receipt.recording_status === "pending" ? "文件已保存，版本记录未完成，待检查" : "结构已保存"} ${saved.path} · SHA-256 ${saved.source_sha256} · 待检查${receipt.requires_regeneration?.length ? " · 需重配：" + receipt.requires_regeneration.join("、") : ""}${receipt.warnings?.length ? " · 提示：" + receipt.warnings.join("、") : ""}${receipt.external_change_detected ? " · 外部修改待核对" : ""}`);
  }

  externalChange(path: string, hash?: string): void { if (path === this.source?.path && hash !== this.source.source_sha256) { this.external = true; this.renderStatus(); } }
  resize(): void { this.viewer?.tjs.onWindowResize(); }
  dispose(): void {
    if (!this.viewer) return;
    ++this.sequence; this.releaseListeners?.(); this.viewerListeners.splice(0).forEach(release => release()); this.fields.clear(); this.fields.detach(); this.controls.dispose();
    if (this.viewer) {
      const viewer = this.viewer as any; viewer.avr.pause(); viewer.tjs._resizeObserver?.disconnect();
      if (viewer.tjs._resizeRaf) cancelAnimationFrame(viewer.tjs._resizeRaf);
      viewer.tjs.controls.dispose();
      for (const gui of [viewer.guiManager.gui, viewer.ops.gui]) {
        // dat.gui's destroy assumes its original auto-placement container;
        // WEAS itself moves both root GUIs, so restore that parent briefly.
        const autoPlace = document.querySelector(".dg.ac");
        if (gui.autoPlace && autoPlace) autoPlace.append(gui.domElement);
        gui.destroy(); gui.domElement.remove();
      }
      const geometries = new Set<any>(), materials = new Set<any>(), textures = new Set<any>();
      for (const scene of [viewer.tjs.scene, viewer.tjs.coordScene, viewer.tjs.legendScene]) scene.traverse((object: any) => {
        if (object.geometry) geometries.add(object.geometry);
        for (const material of Array.isArray(object.material) ? object.material : object.material ? [object.material] : []) {
          materials.add(material); Object.values(material).forEach((value: any) => { if (value?.isTexture) textures.add(value); });
        }
        object.element?.remove();
      });
      geometries.forEach(item => item.dispose()); materials.forEach(item => item.dispose()); textures.forEach(item => item.dispose());
      const renderer = viewer.tjs.renderers.MainRenderer.renderer; renderer.renderLists.dispose(); renderer.dispose(); renderer.forceContextLoss();
      this.viewer = null; this.stage.replaceChildren();
    }
  }
}
