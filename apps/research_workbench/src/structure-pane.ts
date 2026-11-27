import { Atoms, WEAS } from "weas";
import { Dialog, InputDialog, showDialog } from "@jupyterlab/apputils";
import { Matrix3, Vector3 } from "three";
import { WorkbenchApi, errorText } from "./api";

type Triple = [number, number, number];
interface Geometry {
  symbols: string[];
  positions: Triple[];
  cell: Triple[];
  pbc: boolean[];
  site_ids: string[];
}
interface Structure extends Geometry {
  path: string;
  format: string;
  engine?: string;
  source_sha256: string;
  editable: boolean;
  blockers: string[];
  metadata: Record<string, unknown>;
}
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

  constructor(readonly host: HTMLElement, readonly api: WorkbenchApi, readonly notify: (text: string, error?: boolean) => void) {
    host.classList.add("wb-structure-pane");
    const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar";
    this.saveButton.textContent = "保存结构"; this.saveButton.disabled = true;
    this.saveButton.onclick = () => void this.save().catch(error => notify(errorText(error), true));
    const saveAs = document.createElement("button"); saveAs.textContent = "另存为";
    saveAs.onclick = () => void this.save(true).catch(error => notify(errorText(error), true));
    const reload = document.createElement("button"); reload.textContent = "重新读取结构";
    reload.onclick = () => { if (this.source) void this.open(this.source.path); };
    toolbar.append(this.saveButton, saveAs, reload);
    this.status.className = "wb-input-status"; this.status.textContent = "在文件目录右键选择“打开结构”。";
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
    details.append(summary, cell, this.latticeMode, apply, this.metadata);
    const help = document.createElement("p"); help.className = "wb-help";
    help.textContent = "WEAS 原生操作：聚焦视图后 Ctrl+F 搜索操作，G 移动、R 旋转、X 删除；原生 Undo/Redo 只修改浏览器草稿。视角、颜色、周期显示范围不改变输入。项目读写使用后端科学解析器。";
    host.append(toolbar, this.status, this.stage, details, help);
  }

  get dirty(): boolean {
    return !!this.source && !!this.viewer && geometryIdentity(this.geometry()) !== this.baseGeometry;
  }

  get path(): string | null { return this.source?.path ?? null; }

  async open(path: string): Promise<void> {
    if (this.dirty) {
      const result = await showDialog({ title: "切换结构来源", body: "当前结构有未保存几何草稿。切换或重新读取将重建该来源的 Undo/Redo 栈。", buttons: [Dialog.cancelButton(), Dialog.warnButton({ label: "丢弃结构草稿并读取" })] });
      if (!result.button.accept) return;
    }
    const sequence = ++this.sequence;
    try {
      const source = await this.api.get<Structure>("structures", path);
      if (sequence !== this.sequence) return;
      this.source = source; this.external = false; this.aliases.clear();
      const atoms = new Atoms({ symbols: source.symbols, positions: source.positions, cell: source.cell, pbc: source.pbc, attributes: { atom: { [siteAttribute]: source.site_ids } } });
      if (!this.viewer) {
        this.viewer = new WEAS({
          domElement: this.stage, atoms: [atoms],
          guiConfig: { buttons: { import: false, export: false } }
        });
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
        this.stage.addEventListener("atomsUpdated", () => this.renderStatus());
      } else this.viewer.avr.atoms = atoms;
      this.viewer.ops.undoStack = [];
      this.viewer.ops.redoStack = [];
      this.viewer.ops.hideGUI();
      this.baseGeometry = geometryIdentity(this.geometry());
      this.refreshCell(); this.renderStatus(); this.resize();
    } catch (error) { this.notify(errorText(error), true); }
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
      cell: atoms.cell.map(row => [...row] as Triple), pbc: [...atoms.pbc], site_ids: ids
    };
  }

  private renderStatus(): void {
    if (!this.source) return;
    this.saveButton.disabled = !this.source.editable || !this.dirty;
    this.status.textContent = `${this.source.path} · ${this.dirty ? "未保存结构草稿" : "已保存 · 待检查"}${this.external ? " · 磁盘已被外部修改，保存将核对冲突" : ""} · SHA-256 ${this.source.source_sha256}`;
    const geometry = this.geometry();
    this.metadata.textContent = JSON.stringify({ format: this.source.format, engine: this.source.engine, atoms: geometry.symbols.length, coordinates: "cartesian", length_unit: "angstrom", pbc: geometry.pbc, editable: this.source.editable, blockers: this.source.blockers, metadata: this.source.metadata }, null, 2);
  }

  private refreshCell(): void {
    if (!this.viewer) return;
    this.viewer.avr.atoms.cell.flat().forEach((value, index) => { this.cellInputs[index].value = String(value); });
    this.viewer.avr.atoms.pbc.forEach((value, index) => { this.pbcInputs[index].checked = value; });
  }

  private applyCell(): void {
    if (!this.viewer || !this.source?.editable) throw new Error("此结构不可编辑；请查看后端 blocker 或编辑原文。");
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

  async save(asNew = false): Promise<void> {
    if (!this.source || !this.viewer) return;
    if (!this.source.editable && !asNew) throw new Error(this.source.blockers.join(" · ") || "此来源不可无损保存，请另存支持的候选格式。");
    let target: string | undefined;
    if (asNew) {
      const result = await InputDialog.getText({ title: "另存结构到项目相对路径", text: `${this.source.path}.xyz` });
      if (!result.button.accept || !result.value) return;
      target = result.value;
    }
    const geometry = this.geometry();
    if (!asNew && geometryIdentity(geometry) === this.baseGeometry) return;
    const sequence = this.sequence;
    const receipt = await this.api.request<Structure & { structure?: Structure; recording_status?: string; external_change_detected?: boolean }>(this.api.url("structures", this.source.path), "PUT", { base_sha256: this.source.source_sha256, geometry, ...(target ? { save_as: target } : {}) });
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
    this.baseGeometry = geometryIdentity({ symbols: saved.symbols, positions: saved.positions, cell: saved.cell, pbc: saved.pbc, site_ids: saved.site_ids });
    this.external = false; this.renderStatus();
    this.notify(`${receipt.recording_status === "pending" ? "文件已保存，版本记录未完成，待检查" : "结构已保存"} ${saved.path} · SHA-256 ${saved.source_sha256} · 待检查${receipt.external_change_detected ? " · 外部修改待核对" : ""}`);
  }

  externalChange(path: string, hash?: string): void { if (path === this.source?.path && hash !== this.source.source_sha256) { this.external = true; this.renderStatus(); } }
  resize(): void { this.viewer?.tjs.onWindowResize(); }
}
