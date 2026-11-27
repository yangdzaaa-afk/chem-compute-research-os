import { Dialog, showDialog } from "@jupyterlab/apputils";
import { WorkbenchApi, errorText } from "./api";

interface ParameterField {
  key: string;
  value: unknown;
  unit?: string;
  description?: string;
  editable?: boolean;
}
interface Parameters {
  engine: string;
  path: string;
  source_sha256: string;
  raw_text: string;
  fields: ParameterField[];
  blockers?: string[];
}

export class ParametersPane {
  private source: Parameters | null = null;
  private sequence = 0;
  private external = false;
  private saving = false;
  private readonly status = document.createElement("p");
  private readonly fields = document.createElement("div");
  private readonly raw = document.createElement("textarea");
  private readonly inputs = new Map<string, HTMLInputElement>();
  private readonly saveFields = document.createElement("button");
  private readonly saveRaw = document.createElement("button");
  readonly engine = document.createElement("select");

  constructor(readonly host: HTMLElement, readonly api: WorkbenchApi, readonly notify: (text: string, error?: boolean) => void) {
    host.classList.add("wb-parameters-pane");
    const toolbar = document.createElement("div"); toolbar.className = "wb-toolbar";
    for (const engine of ["vasp", "gaussian", "gromacs", "ml"]) {
      const option = document.createElement("option"); option.value = engine; option.textContent = engine; this.engine.append(option);
    }
    this.engine.setAttribute("aria-label", "参数引擎");
    this.saveFields.textContent = "保存字段修改"; this.saveRaw.textContent = "保存原文";
    this.saveFields.onclick = () => void this.save("fields").catch(error => notify(errorText(error), true));
    this.saveRaw.onclick = () => void this.save("raw").catch(error => notify(errorText(error), true));
    toolbar.append(this.engine, this.saveFields, this.saveRaw);
    this.status.className = "wb-input-status"; this.status.textContent = "在文件目录右键选择“打开参数”。";
    const original = document.createElement("label"); original.className = "wb-raw-label"; original.textContent = "输入文件原文（未知字段与注释由后端保留）";
    this.raw.className = "wb-raw-editor"; this.raw.spellcheck = false;
    this.raw.setAttribute("aria-label", "参数文件原文"); this.raw.oninput = () => this.renderStatus();
    original.append(this.raw);
    this.fields.className = "wb-parameter-fields";
    host.append(toolbar, this.status, this.fields, original);
    this.renderStatus();
  }

  get dirty(): boolean { return !!this.source && (this.raw.value !== this.source.raw_text || Object.keys(this.updates()).length > 0); }
  get path(): string | null { return this.source?.path ?? null; }

  async open(path: string, engine?: string): Promise<void> {
    if (this.dirty) {
      const result = await showDialog({ title: "切换参数文件", body: "当前参数有未保存草稿；切换将丢弃这份草稿。", buttons: [Dialog.cancelButton(), Dialog.warnButton({ label: "丢弃草稿并读取" })] });
      if (!result.button.accept) return;
    }
    if (engine) this.engine.value = engine;
    else if (/\.(?:gjf|com)$/i.test(path)) this.engine.value = "gaussian";
    else if (/\.(?:mdp|gro|top|itp)$/i.test(path)) this.engine.value = "gromacs";
    const sequence = ++this.sequence;
    try {
      const source = await this.api.request<Parameters>(this.api.url("parameters", path) + `?engine=${encodeURIComponent(this.engine.value)}`);
      if (sequence !== this.sequence) return;
      this.load(source);
    } catch (error) { this.notify(errorText(error), true); }
  }

  private load(source: Parameters): void {
    this.source = source; this.external = false; this.raw.value = source.raw_text;
    this.engine.value = source.engine; this.fields.replaceChildren(); this.inputs.clear();
    for (const field of source.fields || []) {
      const label = document.createElement("label"); label.textContent = `${field.key}${field.unit ? ` (${field.unit})` : ""}`;
      if (field.description) label.title = field.description;
      const input = document.createElement("input"); input.setAttribute("aria-label", field.key);
      input.value = typeof field.value === "object" ? JSON.stringify(field.value) : String(field.value ?? "");
      input.dataset.original = input.value; input.disabled = field.editable === false;
      input.oninput = () => this.renderStatus(); this.inputs.set(field.key, input); label.append(input); this.fields.append(label);
    }
    this.renderStatus();
  }

  private updates(): Record<string, unknown> {
    const updates: Record<string, unknown> = {};
    for (const [key, input] of this.inputs) if (input.value !== input.dataset.original) updates[key] = input.value;
    return updates;
  }

  private renderStatus(): void {
    const source = this.source;
    const fieldsChanged = Object.keys(this.updates()).length > 0;
    const rawChanged = !!source && this.raw.value !== source.raw_text;
    this.saveFields.disabled = !source || !fieldsChanged || rawChanged;
    this.saveRaw.disabled = !source || !rawChanged || fieldsChanged;
    if (!source) return;
    this.status.textContent = `${source.path} · ${this.dirty ? "未保存" : "已保存 · 待检查"} · SHA-256 ${source.source_sha256}${this.external ? " · 磁盘已修改，保存将核对版本" : ""}${fieldsChanged && rawChanged ? " · 字段和原文均有修改；先撤销其中一份草稿以明确保存内容" : ""}${source.blockers?.length ? ` · ${source.blockers.join(" · ")}` : ""}`;
  }

  async save(mode: "fields" | "raw"): Promise<void> {
    if (!this.source || this.saving) return;
    const sequence = this.sequence;
    this.saving = true; this.host.inert = true;
    try {
      const receipt = await this.api.request<Parameters & { parameters?: Parameters; recording_status?: string; external_change_detected?: boolean }>(this.api.url("parameters", this.source.path) + `?engine=${encodeURIComponent(this.source.engine)}`, "PUT", {
        base_sha256: this.source.source_sha256,
        ...(mode === "fields" ? { updates: this.updates() } : { raw_text: this.raw.value })
      });
      const source = receipt.parameters ?? receipt;
      if (sequence !== this.sequence) return;
      this.load(source); this.notify(`${receipt.recording_status === "pending" ? "文件已保存，版本记录未完成，待检查" : "参数已保存"} ${source.path} · SHA-256 ${source.source_sha256} · 待检查${receipt.external_change_detected ? " · 外部修改待核对" : ""}`);
    } finally { this.saving = false; this.host.inert = false; }
  }

  externalChange(path: string, hash?: string): void { if (path === this.source?.path && hash !== this.source.source_sha256) { this.external = true; this.renderStatus(); } }
}
