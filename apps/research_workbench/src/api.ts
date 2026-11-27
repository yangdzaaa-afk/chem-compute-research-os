export interface Project {
  id: string;
  name: string;
  root: string;
  engines?: Record<string, unknown> | string[];
  backend?: unknown;
  profile?: unknown;
  capabilities?: Record<string, unknown>;
  blockers?: string[];
  availability?: "available" | "unavailable";
  error?: string | null;
  [key: string]: unknown;
}

export interface ProjectCatalog {
  projects: Project[];
  default_project?: string | null;
  observed_at?: string;
  catalog_errors?: ReadIssue[];
}
export interface ReadIssue { project_id?: string; project_root?: string; source?: string; error: string }
export interface HubTask extends Record<string, any> {
  project_id: string; project_name: string; project_root: string;
  task_id: string;
}
export interface TaskOverview {
  tasks: HubTask[];
  project_errors?: ReadIssue[];
  observed_at?: string;
}

export async function requestJson<T>(url: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(url, {
    method, cache: "no-store", credentials: "same-origin",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = typeof data.detail === "object" && data.detail ? { ...data, ...data.detail }
      : typeof data.details === "object" && data.details ? { ...data, ...data.details } : data;
    const message = [detail.message, detail.code, detail.error, Array.isArray(detail.blockers) ? detail.blockers.join(" · ") : null, typeof data.detail === "string" ? data.detail : null].filter(Boolean).join(" · ") || `HTTP ${response.status}`;
    throw new ApiError(response.status, detail, message, response);
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

export class ApiError extends Error {
  constructor(readonly status: number, readonly detail: Record<string, unknown>, message: string, readonly response: Response) {
    super(message);
    this.name = "ApiError";
  }
}

export function encodePath(path: string): string {
  return path.split("/").map(encodeURIComponent).join("/");
}

export class WorkbenchApi {
  constructor(readonly project: Project) {}

  url(resource: string, path = ""): string {
    const suffix = path ? `/${encodePath(path)}` : "/";
    return `/api/projects/${encodeURIComponent(this.project.id)}/${resource}${suffix}`;
  }

  async request<T>(url: string, method = "GET", body?: unknown): Promise<T> {
    return requestJson<T>(url, method, body);
  }

  get<T>(resource: string, path = ""): Promise<T> {
    return this.request<T>(this.url(resource, path));
  }
}

export function errorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 409) {
    return `版本冲突，草稿已保留。${error.message} 磁盘版：${error.detail.current_sha256 ?? "Not provided"}`;
  }
  return error instanceof Error ? error.message : String(error);
}
