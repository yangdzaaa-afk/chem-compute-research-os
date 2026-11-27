import { WorkbenchApi, errorText } from "./api";
import { Geometry, Structure } from "./structure-visuals";

export interface CandidateStep { operation: string; parameters: Record<string, unknown> }
export interface CandidatePreview { geometry: Geometry; lineage: { source_sha256: string; operation: string; parameters: Record<string, unknown>; site_mapping?: unknown; protocol_version?: string }; warnings: string[]; requires_regeneration: string[]; contact_report?: Record<string, unknown> }
const examples: Record<string, Record<string, unknown>> = {
  translate: { site_ids: [], vector: [0, 0, 0] }, rotate: { site_ids: [], axis: [0, 0, 1], angle_degrees: 0, center: [0, 0, 0] },
  constraints: { site_ids: [], mask: [true, true, true], basis: "cartesian", mode: "set" },
  supercell: { repeat: [2, 2, 1] }, center: { vacuum: 10, axis: [2] },
  surface: { miller: [0, 0, 1], layers: 3, vacuum: 10, termination: 0, conventional_cell: true },
  vacancy: { site_ids: [] }, substitute: { site_ids: [], symbol: "" },
  adsorbate: { molecule_path: "", molecule_index: 0, height: 2, height_reference: "surface_top", binding_site_id: "", position_xy: [0, 0], molecule_axis: [0, 0, 1], direction: [0, 0, 1] }
};
const titles: Record<string, string> = { translate: "所选原子平移 (Å)", rotate: "所选原子旋转 (°)", constraints: "固定 / 分方向约束", supercell: "扩胞候选", center: "真空与居中候选 (Å)", surface: "Miller 表面候选", vacancy: "空位候选", substitute: "替换 / 掺杂候选", adsorbate: "分子吸附候选" };
const parameterTitles: Record<string, string> = { vector: "平移向量 [x,y,z] / Å", axis: "旋转轴 [x,y,z] / 居中方向 [0,1,2]", angle_degrees: "旋转角 / °", center: "旋转中心 [x,y,z] / Å", mask: "固定方向 [x,y,z]（true 为固定）", basis: "约束基底 cartesian / fractional", mode: "约束操作 set / remove", repeat: "扩胞倍数 [a,b,c] 或整数 3×3 矩阵", vacuum: "真空厚度 / Å", miller: "Miller 晶面指数 [h,k,l]", layers: "表面层数", termination: "终止面（当前为 0）", conventional_cell: "使用常规晶胞 true / false", symbol: "替换元素符号", molecule_path: "吸附分子项目相对路径", molecule_index: "分子锚点原子（从 0 开始）", height: "距基底最高表面的锚点高度 / Å", height_reference: "高度参考 surface_top", binding_site_id: "基底锚点 site_id（留空用下方 XY）", position_xy: "锚点 Cartesian [x,y] / Å", molecule_axis: "分子方向向量 [x,y,z]", direction: "对齐目标方向 [x,y,z]" };

/** All modelling proposals are backend previews. Accepting one is a native
 * browser undo step; persistence requires a separate explicit candidate save. */
export class StructureModeling {
  readonly node = document.createElement("details");
  private readonly operation = document.createElement("select");
  private readonly fields = document.createElement("div");
  private readonly preview = document.createElement("pre");
  private readonly previewSummary = document.createElement("p");
  private readonly capabilityNote = document.createElement("p");
  private readonly run = document.createElement("button");
  private readonly accept = document.createElement("button");
  private proposed: CandidatePreview | null = null;
  private proposedFrom = "";
  private generation = 0;
  private source: Structure | null = null;

  constructor(readonly api: WorkbenchApi, readonly geometry: () => Geometry, readonly selectedIds: () => string[], readonly apply: (preview: CandidatePreview) => void, readonly notify: (text: string, error?: boolean) => void) {
    const summary = document.createElement("summary"); summary.textContent = "构建候选 · 预览 → 采用 → 另存";
    this.operation.setAttribute("aria-label", "候选构建操作"); this.operation.onchange = () => this.renderFields();
    this.run.textContent = "预览候选"; this.run.onclick = () => void this.makePreview();
    this.accept.textContent = "采用到浏览器草稿"; this.accept.disabled = true;
    this.accept.onclick = () => {
      if (!this.proposed) return;
      if (this.proposedFrom !== JSON.stringify(this.geometry())) { this.notify("预览之后草稿已变化，请重新预览；当前草稿保留。", true); this.proposed = null; this.accept.disabled = true; return; }
      this.apply(this.proposed); this.proposed = null; this.accept.disabled = true;
    };
    const hint = document.createElement("p"); hint.textContent = "站点使用当前选择；参数须明确填写。预览不保存文件，采用后可 Undo。扩胞、缺陷和表面须另存新候选，并核对关联输入需再生项目。";
    this.preview.className = "wb-candidate-preview";
    this.fields.className = "wb-candidate-fields";
    const details = document.createElement("details"), detailedTitle = document.createElement("summary"); detailedTitle.textContent = "预览的晶胞、站点映射与完整记录"; details.append(detailedTitle, this.preview);
    this.node.append(summary, hint, this.operation, this.capabilityNote, this.fields, this.run, this.accept, this.previewSummary, details);
  }
  setSource(source: Structure): void {
    this.source = source; ++this.generation; this.proposed = null; this.accept.disabled = true; this.preview.textContent = ""; this.previewSummary.textContent = "";
    this.operation.replaceChildren();
    (source.candidate_operations || []).forEach(capability => {
      const name = typeof capability === "string" ? capability : capability.operation;
      if (!(name in examples)) return;
      const option = document.createElement("option"); option.value = name; option.textContent = titles[name];
      if (typeof capability !== "string" && !capability.supported) { option.disabled = true; option.title = capability.reason || "来源不支持此候选操作"; option.textContent += " · 不可用"; }
      this.operation.append(option);
    });
    this.operation.value = Array.from(this.operation.options).find(option => !option.disabled)?.value || "";
    this.node.hidden = !this.operation.options.length; this.renderFields();
  }
  private renderFields(): void {
    ++this.generation; this.fields.replaceChildren(); this.proposed = null; this.accept.disabled = true;
    this.run.disabled = !this.operation.value;
    const capability = this.source?.candidate_operations?.find(item => typeof item !== "string" && item.operation === this.operation.value);
    const reasons = [...new Set((this.source?.candidate_operations || []).flatMap(item => typeof item !== "string" && !item.supported && item.reason ? [item.reason] : []))];
    this.capabilityNote.textContent = !this.operation.value ? "此来源当前没有可用的候选构建操作：" + (reasons.join(" · ") || "请查看来源与格式能力。") : typeof capability === "object" ? [capability.reason === "explicit_candidate_preview" ? "通过科学库显式预览；采用后另存新结构" : capability.reason, capability.requires_regeneration?.length ? `需重配：${capability.requires_regeneration.join("、")}` : ""].filter(Boolean).join(" · ") : "";
    for (const [key, value] of Object.entries(examples[this.operation.value] || {})) {
      if (key === "site_ids") continue;
      const label = document.createElement("label"); label.textContent = parameterTitles[key] || key; label.title = key;
      const input = document.createElement("input"); input.dataset.parameter = key;
      input.value = typeof value === "string" ? value : JSON.stringify(value);
      input.setAttribute("aria-label", `候选 ${key}`); label.append(input); this.fields.append(label);
    }
  }
  private async makePreview(): Promise<void> {
    if (!this.source) return;
    const generation = ++this.generation, initial = this.geometry();
    try {
      const parameters: Record<string, unknown> = {};
      this.fields.querySelectorAll<HTMLInputElement>("input[data-parameter]").forEach(input => {
        const key = input.dataset.parameter!;
        if (typeof examples[this.operation.value][key] === "string") parameters[key] = input.value;
        else parameters[key] = JSON.parse(input.value);
      });
      if ("site_ids" in examples[this.operation.value]) parameters.site_ids = this.selectedIds();
      if (this.operation.value === "adsorbate") {
        const moleculePath = String(parameters.molecule_path || "");
        if (!moleculePath) throw new Error("请指定项目内吸附分子结构相对路径。");
        const molecule = await this.api.get<Structure>("structures", moleculePath);
        parameters.adsorbate_geometry = { symbols: molecule.symbols, positions: molecule.positions, cell: molecule.cell, pbc: molecule.pbc, site_ids: molecule.site_ids, constraints: molecule.constraints || [], site_properties: molecule.site_properties || molecule.metadata?.site_properties || {} };
        parameters.adsorbate_source = { path: moleculePath, source_sha256: molecule.source_sha256 };
        if (parameters.binding_site_id) delete parameters.position_xy; else delete parameters.binding_site_id;
        delete parameters.molecule_path;
      }
      this.preview.textContent = "正在通过科学库生成候选…";
      const result = await this.api.request<CandidatePreview>(this.api.url("structures", this.source.path) + "/preview", "POST", { base_sha256: this.source.source_sha256, geometry: initial, operation: this.operation.value, parameters });
      if (generation !== this.generation) return;
      if (JSON.stringify(initial) !== JSON.stringify(this.geometry())) throw new Error("预览期间草稿已变化，请重新预览。");
      this.proposed = result; this.proposedFrom = JSON.stringify(initial); this.accept.disabled = false;
      const contact = result.contact_report;
      this.previewSummary.textContent = `${titles[result.lineage.operation] || result.lineage.operation} · ${result.geometry.symbols.length} 个真实站点${result.requires_regeneration?.length ? ` · 需重配：${result.requires_regeneration.join("、")}` : ""}${contact ? ` · 接近对 ${contact.too_close_count}（阈值 ${contact.minimum_distance} Å）；筛选范围内最小距离 ${contact.minimum_observed_distance ?? "Not provided"} Å · 接近筛查不代表科学资格通过` : ""}${result.warnings?.length ? ` · 提示：${result.warnings.join("、")}` : ""}`;
      this.preview.textContent = JSON.stringify({ atoms: result.geometry.symbols.length, cell: result.geometry.cell, contact_report: result.contact_report, warnings: result.warnings, requires_regeneration: result.requires_regeneration, lineage: result.lineage }, null, 2);
    } catch (error) { this.preview.textContent = errorText(error); this.notify(errorText(error), true); }
  }
}
