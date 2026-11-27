import { WorkbenchApi, errorText } from "./api";
import { Geometry, NativeViewer } from "./structure-visuals";

interface FieldData {
  schema_version: string; dimensions: number[]; origin: number[]; cell: number[][]; step_vectors: number[][];
  values: number[]; component: string; unit: string; source_sha256: string; source_byte_size?: number; byte_size?: number; source_dimensions: number[]; downsample: Record<string, unknown>;
  structure: Geometry;
}
export class StructureFields {
  readonly node = document.createElement("details");
  private readonly path = document.createElement("input");
  private readonly component = document.createElement("input");
  private readonly quality = document.createElement("select");
  private readonly resolution = document.createElement("input");
  private readonly isovalue = document.createElement("input");
  private readonly opacity = document.createElement("input");
  private readonly positive = document.createElement("input");
  private readonly negative = document.createElement("input");
  private readonly metadata = document.createElement("pre");
  private readonly summary = document.createElement("p");
  private data: FieldData | null = null;
  private viewer: NativeViewer | null = null;
  private sequence = 0;
  constructor(readonly api: WorkbenchApi, readonly notify: (text: string, error?: boolean) => void) {
    const summary = document.createElement("summary"); summary.textContent = "场数据与等值面";
    this.path.placeholder = "CHGCAR / ELFCAR / LOCPOT / cube 相对路径"; this.path.setAttribute("aria-label", "场数据相对路径");
    this.component.placeholder = "component（留空由源格式声明）"; this.component.setAttribute("aria-label", "场分量");
    for (const [value, label] of [["100000", "低 · 最多 100000 网格点"], ["500000", "标准 · 最多 500000 网格点"], ["1000000", "高 · 最多 1000000 网格点"]]) { const option = document.createElement("option"); option.value = value; option.textContent = label; this.quality.append(option); }
    this.quality.value = "500000"; this.quality.setAttribute("aria-label", "派生网格质量");
    this.resolution.placeholder = "可选各轴显示上限，例如 [80,80,80]"; this.resolution.setAttribute("aria-label", "场网格各轴分辨率上限");
    const load = document.createElement("button"); load.textContent = "加载派生网格"; load.onclick = () => void this.load();
    this.isovalue.type = "number"; this.isovalue.step = "any"; this.isovalue.value = "0.1"; this.isovalue.setAttribute("aria-label", "等值面绝对值");
    this.opacity.type = "range"; this.opacity.min = "0.05"; this.opacity.max = "1"; this.opacity.step = "0.05"; this.opacity.value = "0.5"; this.opacity.setAttribute("aria-label", "等值面透明度");
    this.positive.type = "color"; this.positive.value = "#2877d4"; this.positive.setAttribute("aria-label", "正等值面颜色");
    this.negative.type = "color"; this.negative.value = "#dc6b42"; this.negative.setAttribute("aria-label", "负等值面颜色");
    const draw = document.createElement("button"); draw.textContent = "更新正负等值面"; draw.onclick = () => this.draw();
    const clear = document.createElement("button"); clear.textContent = "清除场显示"; clear.onclick = () => this.clear();
    const hint = document.createElement("p"); hint.textContent = "只有明确加载时请求网格；旋转与缩放完全在本地。降采样仅用于显示，单位与来源按文件声明。";
    const details = document.createElement("details"), title = document.createElement("summary"); title.textContent = "网格来源、坐标映射与降采样记录"; details.append(title, this.metadata);
    this.node.append(summary, hint, this.path, this.component, this.quality, this.resolution, load, this.isovalue, this.opacity, this.positive, this.negative, draw, clear, this.summary, details);
  }
  attach(viewer: NativeViewer): void { this.viewer = viewer; }
  detach(): void { this.viewer = null; }
  async load(): Promise<void> {
    if (!this.viewer || !this.path.value) return;
    const sequence = ++this.sequence;
    try {
      this.metadata.textContent = "读取场头与派生均匀网格…";
      const resolution = this.resolution.value.trim() ? JSON.parse(this.resolution.value) : null;
      if (resolution && (!Array.isArray(resolution) || resolution.length !== 3 || !resolution.every(value => Number.isInteger(value) && value > 0))) throw new Error("各轴分辨率上限须是三个正整数，例如 [80,80,80]。");
      const data = await this.api.request<FieldData>(this.api.url("fields", this.path.value), "POST", { ...(this.component.value ? { component: this.component.value } : {}), max_points: Number(this.quality.value), ...(resolution ? { resolution } : {}) });
      if (sequence !== this.sequence) return;
      if (data.schema_version !== "chem_compute.core.project_field.v1") throw new Error("不支持的场数据契约。");
      if (!this.matches(data.structure)) throw new Error("场关联结构与当前浏览器几何不匹配（元素、顺序、坐标或晶胞）。请打开匹配的关联结构后再加载；当前输入和草稿保持原样。");
      this.data = data;
      this.viewer.avr.setVolumetricData({ dims: data.dimensions, cell: data.cell, origin: data.origin, values: data.values });
      this.summary.textContent = `${data.component} · 单位 ${data.unit} · 原网格 ${data.source_dimensions.join(" × ")} → 显示 ${data.dimensions.join(" × ")}${data.source_dimensions.some((value, axis) => value !== data.dimensions[axis]) ? " · 已降采样，仅用于显示" : " · 保留原网格分辨率"}`;
      this.metadata.textContent = JSON.stringify({ component: data.component, unit: data.unit, source_sha256: data.source_sha256, source_byte_size: data.source_byte_size ?? data.byte_size ?? "Not provided", source_dimensions: data.source_dimensions, dimensions: data.dimensions, origin: data.origin, step_vectors: data.step_vectors, downsample: data.downsample }, null, 2);
      this.draw();
    } catch (error) { this.metadata.textContent = errorText(error); this.notify(errorText(error), true); }
  }
  private matches(structure: Geometry): boolean {
    if (!this.viewer) return false;
    const current = this.viewer.avr.atoms;
    return structure.symbols.length === current.symbols.length && structure.symbols.every((symbol, index) => symbol === (current.species[current.symbols[index]]?.element || current.symbols[index]))
      && structure.positions.every((row, index) => row.every((value, axis) => Math.abs(value - current.positions[index][axis]) <= 1e-6))
      && structure.cell.every((row, index) => row.every((value, axis) => Math.abs(value - current.cell[index][axis]) <= 1e-6))
      && structure.pbc.every((value, axis) => value === current.pbc[axis]);
  }
  geometryChanged(): void {
    if (this.data && !this.matches(this.data.structure)) { this.clear(); this.summary.textContent = "结构草稿已变化，关联场已移除；请核对结构与来源后显式重新加载。"; }
  }
  private draw(): void {
    if (!this.viewer || !this.data) return;
    const value = Number(this.isovalue.value);
    if (!Number.isFinite(value) || value < 0) { this.notify("等值面绝对值须为非负有限数值。", true); return; }
    const settings = { positive: { isovalue: value, color: this.positive.value, opacity: Number(this.opacity.value), mode: 1, step_size: 1 }, negative: { isovalue: -value, color: this.negative.value, opacity: Number(this.opacity.value), mode: 1, step_size: 1 } };
    this.viewer.avr.isosurfaceManager.setSettings(settings); this.viewer.avr.isosurfaceManager.drawIsosurfaces();
  }
  clear(): void {
    ++this.sequence; this.data = null;
    if (this.viewer) { this.viewer.avr.isosurfaceManager.setSettings({}); this.viewer.avr.setVolumetricData(null); }
    this.metadata.textContent = ""; this.summary.textContent = "";
  }
}
