import { Box3, Color, Matrix3, Vector2, Vector3, WebGLRenderer } from "three";

// WEAS 0.2.10 publishes a partial type surface; these adapters use the pinned
// native runtime rather than copying its editor or scientific parsers.
export type NativeViewer = any;
export type Triple = [number, number, number];
export interface Geometry {
  symbols: string[]; positions: Triple[]; cell: Triple[]; pbc: boolean[]; site_ids: string[];
  constraints?: { site_id: string; mask: boolean[]; basis: "cartesian" | "fractional" }[];
  site_properties?: Record<string, unknown[]>;
}
export interface Capability { supported: boolean; reason?: string; unit?: string; precision?: string; requires_regeneration?: string[] }
export interface Structure extends Geometry {
  path: string; format: string; engine?: string; source_sha256: string; editable: boolean;
  blockers: string[]; metadata: Record<string, any>;
  writable?: boolean;
  capabilities?: { operations: Record<string, Capability>; save_formats: (Capability & { format: string })[]; save_in_place?: Capability };
  candidate_operations?: (string | (Capability & { operation: string }))[];
}
export interface CameraView {
  type: string; position: number[]; target: number[]; up: number[]; zoom: number; fov: number;
  orthographic?: number[];
}
export function cameraView(viewer: NativeViewer): CameraView {
  const camera = viewer.tjs.camera;
  return { type: viewer.tjs.cameraType, position: camera.position.toArray(), target: viewer.tjs.controls.target.toArray(), up: camera.up.toArray(), zoom: camera.zoom, fov: viewer.tjs.perspectiveCamera.fov, ...(camera.isOrthographicCamera ? { orthographic: [camera.left, camera.right, camera.top, camera.bottom] } : {}) };
}
export function restoreCamera(viewer: NativeViewer, view: CameraView): void {
  if (viewer.tjs.cameraType !== view.type) {
    viewer.tjs.controls.dispose(); viewer.tjs.cameraType = view.type;
  }
  const camera = viewer.tjs.camera;
  camera.position.fromArray(view.position); camera.up.fromArray(view.up);
  camera.zoom = view.zoom;
  if (camera.isOrthographicCamera && view.orthographic) [camera.left, camera.right, camera.top, camera.bottom] = view.orthographic;
  viewer.tjs.perspectiveCamera.fov = view.fov;
  viewer.tjs.controls.target.fromArray(view.target);
  camera.lookAt(viewer.tjs.controls.target); camera.updateProjectionMatrix(); viewer.tjs.controls.update();
}
/** Fit the actual native atom meshes (including their displayed radii), plus
 * a visible cell. Native's fixed +10 Å padding makes small molecules tiny. */
export function fitVisible(viewer: NativeViewer): void {
  const tjs = viewer.tjs, box = new Box3(); tjs.scene.updateMatrixWorld(true);
  for (const object of [viewer.avr.atomManager.meshes.atom, viewer.avr.atomManager.meshes.image, viewer.avr.cellManager.cellMesh, ...tjs.scene.children.filter((item: any) => item.userData?.type === "anyMesh")]) {
    if (!object || object.count === 0) continue;
    let visible = true; for (let parent = object; parent; parent = parent.parent) if (!parent.visible) visible = false;
    if (!visible) continue;
    if (object.isInstancedMesh) { object.computeBoundingBox(); if (object.boundingBox) box.union(object.boundingBox.clone().applyMatrix4(object.matrixWorld)); }
    else if (object.geometry) { object.geometry.computeBoundingBox(); if (object.geometry.boundingBox) box.union(object.geometry.boundingBox.clone().applyMatrix4(object.matrixWorld)); }
  }
  if (box.isEmpty()) return;
  const center = box.getCenter(new Vector3()), size = box.getSize(new Vector3());
  const direction = tjs.camera.position.clone().sub(tjs.controls.target).normalize(); if (!direction.lengthSq()) direction.set(0, 0, 1);
  tjs.updateCameraAndControls({ lookAt: center.toArray(), direction: direction.toArray(), distance: Math.max(size.length() * 2, 2), zoom: 1 });
  const camera = tjs.camera; camera.updateMatrixWorld(true);
  const projected = new Box3();
  for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) projected.expandByPoint(new Vector3(x, y, z).applyMatrix4(camera.matrixWorldInverse));
  const span = projected.getSize(new Vector3()), rendererSize = tjs.renderers.MainRenderer.renderer.getSize(new Vector2()), aspect = rendererSize.x / rendererSize.y;
  const height = Math.max(span.y, span.x / aspect, 0.1) / 0.6;
  if (camera.isOrthographicCamera) { camera.left = -height * aspect / 2; camera.right = -camera.left; camera.top = height / 2; camera.bottom = -camera.top; }
  else { const distance = height / 2 / Math.tan(camera.fov * Math.PI / 360) + span.z / 2; camera.position.copy(center).addScaledVector(direction, distance); camera.lookAt(center); }
  camera.updateProjectionMatrix(); tjs.controls.update(); tjs.render();
}
export function latticeDirection(cell: Triple[], direction: Triple, normal = false): Triple {
  const matrix = new Matrix3().set(...cell.flat() as [number, number, number, number, number, number, number, number, number]).transpose();
  if (Math.abs(matrix.determinant()) < 1e-12) throw new Error("晶胞不可逆，无法计算晶向或晶面法向。");
  const vector = new Vector3(...direction);
  vector.applyMatrix3(normal ? matrix.invert().transpose() : matrix);
  if (vector.lengthSq() < 1e-16) throw new Error("方向不能为零。");
  return vector.normalize().toArray() as Triple;
}

export interface ImageOptions {
  width: number; height: number; transparent: boolean; cell: boolean; axes: boolean;
  labels: boolean; measurements: boolean; legend: boolean;
}

/** Exact-sized PNG from native WebGL plus projected CSS2D text; restores all
 * interactive renderer/camera/layer state even when encoding fails. */
export async function exportPng(viewer: NativeViewer, options: ImageOptions): Promise<Blob> {
  const { width, height } = options;
  if (!Number.isInteger(width) || !Number.isInteger(height) || width < 64 || height < 64 || width > 8192 || height > 8192) throw new Error("PNG 尺寸须为 64–8192 的整数像素。");
  const tjs = viewer.tjs;
  const renderer: WebGLRenderer = tjs.renderers.MainRenderer.renderer;
  const gl = renderer.getContext();
  if (width > gl.getParameter(gl.MAX_RENDERBUFFER_SIZE) || height > gl.getParameter(gl.MAX_RENDERBUFFER_SIZE)) throw new Error("导出尺寸超过当前 GPU renderbuffer 限制。");
  const size = renderer.getSize(new Vector2());
  const ratio = renderer.getPixelRatio();
  const color = renderer.getClearColor(new Color()).clone();
  const alpha = renderer.getClearAlpha();
  const background = tjs.scene.background;
  const camera = cameraView(viewer);
  const cameras = [tjs.orthographicCamera, tjs.perspectiveCamera, tjs.coordCamera, tjs.legendCamera];
  const projections = cameras.map((item: any) => ({ left: item.left, right: item.right, top: item.top, bottom: item.bottom, aspect: item.aspect, zoom: item.zoom }));
  const visibility = new Map<any, boolean>();
  const hide = (object: any, show: boolean) => { if (object) { visibility.set(object, object.visible); object.visible = show && object.visible; } };
  try {
    hide(viewer.avr.cellManager.cellMesh, options.cell);
    hide(viewer.avr.cellManager.cellVectors, options.axes);
    for (const child of tjs.coordScene.children) hide(child, options.axes);
    for (const child of tjs.legendScene.children) hide(child, options.legend);
    for (const label of viewer.avr.ALManager.labels || []) hide(label, options.labels);
    for (const objects of Object.values(viewer.avr.Measurement.meshes || {}) as any[][]) for (const object of objects) hide(object, options.measurements);
    tjs.scene.traverse((object: any) => { if (object.userData?.chemMeasurement) hide(object, options.measurements); });
    if (options.transparent) { tjs.scene.background = null; renderer.setClearColor(0, 0); }
    renderer.setPixelRatio(1); renderer.setSize(width, height, false);
    // Preserve the vertical field of view and centre; update only output aspect.
    const active = tjs.camera;
    if (active.isOrthographicCamera) {
      const halfHeight = (active.top - active.bottom) / 2;
      active.left = -halfHeight * width / height; active.right = -active.left;
    } else active.aspect = width / height;
    active.updateProjectionMatrix();
    tjs.renderers.LabelRenderer.renderer.setSize(width, height);
    await document.fonts.ready;
    tjs.render();
    const canvas = document.createElement("canvas"); canvas.width = width; canvas.height = height;
    const context = canvas.getContext("2d")!;
    context.drawImage(renderer.domElement, 0, 0, width, height);
    // Reuse native CSS2D projection while checking ancestor visibility and
    // camera clipping. Text backgrounds/borders are composited as well.
    const position = new Vector3();
    tjs.scene.traverse((object: any) => {
      if (!object.isCSS2DObject || !object.element) return;
      for (let parent = object; parent; parent = parent.parent) if (!parent.visible) return;
      const style = getComputedStyle(object.element);
      if (style.display === "none" || style.visibility === "hidden" || Number(style.opacity) === 0) return;
      object.getWorldPosition(position); position.project(tjs.camera);
      if (position.z < -1 || position.z > 1) return;
      const text = object.element.textContent || "";
      const fontSize = parseFloat(style.fontSize) || 14;
      const scale = height / size.y;
      context.font = `${style.fontWeight} ${fontSize * scale}px ${style.fontFamily}`;
      const x = (position.x + 1) * width / 2, y = (1 - position.y) * height / 2;
      const textWidth = context.measureText(text).width, padding = 3 * scale;
      if (style.backgroundColor !== "rgba(0, 0, 0, 0)") { context.fillStyle = style.backgroundColor; context.fillRect(x - textWidth / 2 - padding, y - fontSize * scale / 2 - padding, textWidth + 2 * padding, fontSize * scale + 2 * padding); }
      context.fillStyle = style.color; context.textAlign = "center"; context.textBaseline = "middle";
      context.fillText(text, x, y);
    });
    if (options.legend) {
      const symbols: string[] = [...new Set<string>(viewer.avr.atoms.symbols)];
      const font = Math.max(12, Math.round(height / 75)); context.font = `${font}px sans-serif`;
      const x = width - 100, lineHeight = font * 1.6;
      symbols.slice(0, 20).forEach((symbol, index) => {
        const y = height - (symbols.length - index) * lineHeight - 14;
        const setting = viewer.avr.atomManager.settings[symbol];
        context.fillStyle = new Color(setting?.color || "#8794a4").getStyle(); context.beginPath(); context.arc(x, y, font / 3, 0, Math.PI * 2); context.fill();
        context.strokeStyle = "#657080"; context.stroke(); context.fillStyle = "#263449";
        context.textAlign = "left"; context.textBaseline = "middle"; context.fillText(symbol, x + font, y);
      });
    }
    return await new Promise<Blob>((resolve, reject) => canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error("PNG 编码失败。")), "image/png"));
  } finally {
    for (const [object, visible] of visibility) object.visible = visible;
    tjs.scene.background = background; renderer.setClearColor(color, alpha);
    renderer.setPixelRatio(ratio); renderer.setSize(size.x, size.y, false);
    cameras.forEach((item: any, index: number) => { Object.assign(item, projections[index]); item.updateProjectionMatrix(); });
    tjs.renderers.LabelRenderer.renderer.setSize(size.x, size.y);
    restoreCamera(viewer, camera); tjs.render();
  }
}

export function download(data: Blob, name: string): void {
  const url = URL.createObjectURL(data); const link = document.createElement("a");
  link.href = url; link.download = name; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Capture native global/host listeners created during construction so a
 * released viewer does not retain its WebGL scene through bound callbacks. */
export function captureNativeListeners<T>(construct: () => T, stage?: HTMLElement): { value: T; release(): void } {
  const targets: EventTarget[] = [window, document, ...(stage ? [stage] : [])];
  const originals = targets.map(target => target.addEventListener);
  const listeners: [EventTarget, string, EventListenerOrEventListenerObject, boolean | AddEventListenerOptions | undefined][] = [];
  targets.forEach((target, index) => { target.addEventListener = function(type: any, listener: any, options: any) {
    listeners.push([target, type, listener, options]); originals[index].call(target, type, listener, options);
  } as typeof target.addEventListener; });
  try { return { value: construct(), release: () => listeners.forEach(([target, type, listener, options]) => target.removeEventListener(type, listener, options)) }; }
  finally { targets.forEach((target, index) => { target.addEventListener = originals[index]; }); }
}
