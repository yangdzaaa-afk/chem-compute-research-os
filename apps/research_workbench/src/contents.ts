import { Contents, ContentsManager, ServerConnection, ServiceManager } from "@jupyterlab/services";
import { DocumentRegistry } from "@jupyterlab/docregistry";
import { Signal } from "@lumino/signaling";
import { WorkbenchApi } from "./api";

interface DocumentBase {
  context: DocumentRegistry.Context;
  hash: string | null;
  external: boolean;
  recordingPending: boolean;
}
interface SaveReceipt extends Contents.IModel {
  recording_status?: string;
  external_change_detected?: boolean;
  written_sha256?: string;
}

/** One Jupyter drive per registered project; all writes use the shared file API. */
export class ProjectDrive implements Contents.IDrive {
  readonly name: string;
  readonly serverSettings = ServerConnection.makeSettings({ baseUrl: location.origin + "/", wsUrl: "" });
  readonly fileChanged: Signal<Contents.IDrive, Contents.IChangedArgs> = new Signal(this);
  readonly documentChanged = new Signal<this, string>(this);
  private readonly documents = new Map<string, DocumentBase>();
  private readonly observed = new Map<string, string | null>();
  private readonly observedTypes = new Map<string, Contents.ContentType>();
  private disposed = false;

  constructor(readonly api: WorkbenchApi) {
    this.name = api.project.id;
  }

  get isDisposed(): boolean { return this.disposed; }

  dispose(): void {
    this.disposed = true;
    this.documents.clear();
    Signal.clearData(this);
  }

  /**
   * Bind to the document context, rather than the last GET for this path.
   * Jupyter's metadata GET before/after save must never change this base.
   * A successful explicit revert is the only read that advances a loaded base.
   */
  bind(context: DocumentRegistry.Context, localPath: string): void {
    if ([...this.documents.values()].some(item => item.context === context)) return;
    const base: DocumentBase = { context, hash: null, external: false, recordingPending: false };
    this.documents.set(localPath, base);
    void context.ready.then(() => {
      if (context.isDisposed || base.hash !== null) return;
      base.hash = context.contentsModel?.hash ?? null;
      this.documentChanged.emit(localPath);
    });
    const originalRevert = context.revert.bind(context);
    const originalSave = context.save.bind(context);
    context.save = async () => {
      await context.ready;
      const snapshot = context.model.toString();
      await originalSave();
      // Upstream Context clears dirty on receipt even if the user continued
      // typing during the HTTP save. Preserve that later browser draft.
      if (context.model.toString() !== snapshot) context.model.dirty = true;
      this.documentChanged.emit(context.localPath);
    };
    context.revert = async () => {
      await originalRevert();
      // Context keeps its old model when loading failed. Do not clear conflict
      // unless it actually accepted a known disk revision.
      if (context.contentsModel?.hash) {
        base.hash = context.contentsModel.hash;
        base.external = false;
      }
      this.documentChanged.emit(localPath);
    };
    context.pathChanged.connect(() => {
      const next = context.localPath;
      for (const [path, binding] of this.documents) {
        if (binding === base && path !== next) this.documents.delete(path);
      }
      this.documents.set(next, base);
      this.documentChanged.emit(next);
    });
    context.model.stateChanged.connect(() => this.documentChanged.emit(context.localPath));
    context.disposed.connect(() => {
      for (const [path, binding] of this.documents) if (binding === base) this.documents.delete(path);
    });
  }

  documentState(path: string): { hash: string | null; dirty: boolean; external: boolean; recordingPending: boolean; readOnly: boolean } | null {
    const base = this.documents.get(path);
    return base ? { hash: base.hash, dirty: base.context.model.dirty, external: base.external, recordingPending: base.recordingPending, readOnly: base.context.contentsModel?.writable === false } : null;
  }

  private remember(model: Contents.IModel): Contents.IModel {
    this.observed.set(model.path, model.hash ?? null);
    this.observedTypes.set(model.path, model.type);
    const binding = this.documents.get(model.path);
    if (binding?.hash && model.hash && model.hash !== binding.hash) {
      binding.external = true;
      this.documentChanged.emit(model.path);
    }
    if (model.type === "directory" && Array.isArray(model.content)) {
      for (const child of model.content as Contents.IModel[]) this.remember(child);
    }
    return model;
  }

  async get(path: string, options: Contents.IFetchOptions = {}): Promise<Contents.IModel> {
    const query = new URLSearchParams();
    if (options.content === false) query.set("content", "0");
    if (options.format) query.set("format", options.format);
    if (options.type) query.set("type", options.type);
    if (options.hash) query.set("hash", "1");
    return this.remember(await this.api.request<Contents.IModel>(`${this.api.url("contents", path)}?${query}`));
  }

  getDownloadUrl(path: string): Promise<string> {
    return Promise.resolve(`${this.api.url("contents", path)}?download=1`);
  }

  async newUntitled(options: Contents.ICreateOptions = {}): Promise<Contents.IModel> {
    if (options.type === "notebook") throw new Error("Notebook/kernel capability is disabled in Chem Compute.");
    const model = this.remember(await this.api.request<Contents.IModel>(this.api.url("contents", options.path || ""), "POST", options));
    this.fileChanged.emit({ type: "new", oldValue: null, newValue: model });
    return model;
  }

  private expected(path: string): string | null {
    const base = this.documents.get(path);
    if (base) {
      if (!base.hash) throw new Error("文件初始版本尚未加载，不能保存。");
      return base.hash;
    }
    return this.observed.get(path) ?? null;
  }

  private async mutationBase(path: string): Promise<string | null> {
    // Listing a real project is metadata-only. Request the exact target
    // revision only for a mutation, preserving an opened document's base.
    if (this.documents.has(path)) return this.expected(path);
    if (this.observedTypes.get(path) === "directory" || !this.observed.get(path)) {
      const model = await this.get(path, { content: false, hash: true });
      if (!model.hash) throw new Error("文件版本尚未取得，不能修改。");
      return model.hash;
    }
    return this.expected(path);
  }

  async delete(path: string): Promise<void> {
    const expected = await this.mutationBase(path);
    await this.api.request<void>(`${this.api.url("contents", path)}?base_sha256=${encodeURIComponent(expected || "")}`, "DELETE");
    this.observed.delete(path);
    this.fileChanged.emit({ type: "delete", oldValue: { path }, newValue: null });
  }

  async rename(oldPath: string, newPath: string): Promise<Contents.IModel> {
    const expected = await this.mutationBase(oldPath);
    const model = this.remember(await this.api.request<Contents.IModel>(this.api.url("contents", oldPath), "PATCH", {
      path: newPath, base_sha256: expected
    }));
    this.observed.delete(oldPath);
    this.fileChanged.emit({ type: "rename", oldValue: { path: oldPath }, newValue: model });
    return model;
  }

  async save(path: string, options: Partial<Contents.IModel> = {}): Promise<Contents.IModel> {
    if (options.chunk !== undefined && options.chunk !== null) {
      throw new Error("分块上传未启用；请在服务文件大小限制内上传完整文件。");
    }
    const receipt = await this.api.request<SaveReceipt>(this.api.url("contents", path), "PUT", {
      content: options.content, format: options.format, type: options.type || "file", base_sha256: this.expected(path)
    });
    const model = this.remember(receipt);
    const base = this.documents.get(path);
    if (base) {
      base.hash = receipt.written_sha256 ?? model.hash ?? null;
      base.external = !!receipt.external_change_detected;
      base.recordingPending = receipt.recording_status === "pending";
    }
    this.fileChanged.emit({ type: "save", oldValue: null, newValue: model });
    this.documentChanged.emit(path);
    return model;
  }

  async copy(fromFile: string, toDir: string): Promise<Contents.IModel> {
    if (this.observedTypes.get(fromFile) === "directory") throw new Error("目录复制未提供；可使用剪切移动或重命名目录。");
    const model = this.remember(await this.api.request<Contents.IModel>(this.api.url("contents", toDir), "POST", { copy_from: fromFile }));
    this.fileChanged.emit({ type: "new", oldValue: null, newValue: model });
    return model;
  }

  createCheckpoint(path: string): Promise<Contents.ICheckpointModel> {
    return this.api.request(this.api.url("contents", path) + "/checkpoints", "POST", { base_sha256: this.expected(path) });
  }

  listCheckpoints(path: string): Promise<Contents.ICheckpointModel[]> {
    return this.api.request(this.api.url("contents", path) + "/checkpoints");
  }

  async restoreCheckpoint(path: string, id: string): Promise<void> {
    await this.api.request(this.api.url("contents", path) + `/checkpoints/${encodeURIComponent(id)}`, "POST", { base_sha256: this.expected(path) });
    // The disk now has a new revision. A caller must explicitly revert the
    // document to load it; restoring a checkpoint never overwrites a buffer.
    this.externalChange(path);
  }

  deleteCheckpoint(path: string, id: string): Promise<void> {
    return this.api.request(this.api.url("contents", path) + `/checkpoints/${encodeURIComponent(id)}`, "DELETE");
  }

  externalChange(path: string, hash?: string): void {
    const base = this.documents.get(path);
    if (base && hash !== base.hash) base.external = true;
    this.fileChanged.emit({ type: "save", oldValue: null, newValue: { path, name: path.split("/").pop(), hash } });
    this.documentChanged.emit(path);
  }

  async refreshDocumentMetadata(): Promise<void> {
    await Promise.allSettled([...this.documents.keys()].map(path => this.get(path, { content: false, hash: true })));
  }
}

/**
 * Implements the service capabilities used by FileBrowser, DocumentManager
 * and Context, without constructing Jupyter's polling ServiceManager.
 * Unsupported capabilities fail locally; none can make a server request.
 */
export function createServices(drive: ProjectDrive): ServiceManager.IManager {
  const contents = new ContentsManager({ defaultDrive: drive, serverSettings: drive.serverSettings });
  const ready = Promise.resolve();
  const disabled = (name: string) => () => { throw new Error(`${name} is disabled in the local project workbench.`); };
  const capability = (name: string) => {
    const sender = {};
    return {
      isDisposed: false, isReady: true, isActive: false, ready,
      serverSettings: drive.serverSettings,
      connectionFailure: new Signal(sender), runningChanged: new Signal(sender), specsChanged: new Signal(sender),
      running: function* () { /* no kernels or sessions */ },
      refreshRunning: async () => {}, refreshSpecs: async () => {},
      stopIfNeeded: async () => {},
      specs: { default: "", kernelspecs: {} },
      startNew: disabled(name), connectTo: disabled(name), shutdown: disabled(name), shutdownAll: disabled(name),
      isAvailable: () => false, dispose: () => {}
    };
  };
  const sender = {};
  return {
    contents, serverSettings: drive.serverSettings, ready, isReady: true, isDisposed: false,
    connectionFailure: new Signal(sender),
    sessions: capability("Session"), kernels: capability("Kernel"), kernelspecs: capability("KernelSpec"),
    terminals: capability("Terminal"), events: capability("Jupyter event stream"),
    settings: capability("Jupyter settings"), workspaces: capability("Jupyter workspace"),
    builder: capability("Jupyter build"), nbconvert: capability("Notebook conversion"), user: capability("Jupyter user"),
    dispose: () => contents.dispose()
  } as unknown as ServiceManager.IManager;
}
