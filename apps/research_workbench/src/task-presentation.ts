/** User-facing formatting for task cards.
 *
 * This module deliberately only formats values for display.  It does not
 * change scheduler observations, task state, or the resource protocol.
 */

export const MISSING_LABEL = "未提供";

const STATUS_LABELS: Record<string, string> = {
  planned: "已规划",
  draft: "草稿",
  preparing: "准备中",
  prepared: "已准备",
  checked: "已检查",
  checking: "检查中",
  passed: "通过",
  ready: "已就绪",
  configuration_required: "需要配置",
  configuring: "配置中",
  submitted: "已提交",
  submitting: "提交中",
  pending: "排队中",
  queued: "排队中",
  queue: "排队中",
  pd: "排队中",
  cf: "配置中",
  running: "运行中",
  active: "运行中",
  r: "运行中",
  completing: "收尾中",
  cg: "收尾中",
  cd: "已完成",
  collecting: "回收中",
  analyzing: "分析中",
  analyzed: "已分析",
  completed: "已完成",
  complete: "已完成",
  success: "已完成",
  succeeded: "已完成",
  done: "已完成",
  failed: "失败",
  failure: "失败",
  f: "失败",
  timeout: "超时",
  to: "超时",
  out_of_memory: "内存不足",
  oom: "内存不足",
  node_fail: "节点失败",
  nf: "节点失败",
  boot_fail: "启动失败",
  bf: "启动失败",
  cancelled: "已取消",
  canceled: "已取消",
  ca: "已取消",
  deadline: "超过截止时间",
  dl: "超过截止时间",
  preempted: "资源被抢占",
  pr: "资源被抢占",
  requeued: "已重新排队",
  rq: "已重新排队",
  requeue_fed: "已重新排队",
  rf: "已重新排队",
  requeue_hold: "重新排队后暂停",
  rh: "重新排队后暂停",
  resizing: "调整资源中",
  rs: "调整资源中",
  revoked: "作业分配已撤回",
  rv: "作业分配已撤回",
  signaling: "正在发送信号",
  si: "正在发送信号",
  special_exit: "等待处理特殊退出",
  se: "等待处理特殊退出",
  stage_out: "正在传出数据",
  so: "正在传出数据",
  suspended: "已暂停",
  s: "已暂停",
  st: "已停止",
  uncertain: "状态待核对",
  blocked: "受阻",
  attention: "需处理",
  needs_attention: "需处理",
  stale: "观察已过期",
  unknown: "状态未知",
  not_checked: "未检查",
  stale_check: "检查已过期",
  not_parsed: "未解析",
  parsed: "已解析",
  not_qualified: "尚未具备科学资格",
  not_evaluated: "尚未评估",
  engineering_validation: "仅工程验证",
  engineering_validation_only: "仅工程验证",
  fixture_validated_only: "仅样例验证",
  caller_and_engine_gates_required: "待科学检查",
  qualified: "已通过科学资格检查",
  scientific_qualification_passed: "已通过科学资格检查",
  stopped: "已停止",
  idle: "空闲",
  monitoring: "监测中",
  expired: "已过期",
};

function key(value: string): string {
  return value.trim().toLowerCase().replace(/[\s-]+/g, "_");
}

function absent(value: unknown): boolean {
  return value === undefined || value === null || typeof value === "string" && ["", "not provided", "n/a", "none", "(null)"].includes(value.trim().toLowerCase());
}

/** Map common lifecycle and scheduler states to concise Chinese labels. */
export function formatStatus(value: unknown): string {
  if (absent(value)) return MISSING_LABEL;
  if (typeof value !== "string") return formatText(value);
  const raw = value.trim();
  if (!raw) return MISSING_LABEL;
  const state = key(raw.replace(/\s+by\s+.*$/i, "").split("+")[0]);
  return STATUS_LABELS[state] || (/[^\x00-\x7f]/.test(raw) ? raw : "其他状态（详情见提示）");
}

/** Keep the original value available to a tooltip/details view when useful. */
export function rawValue(value: unknown): string | undefined {
  if (value === undefined || value === null || value === "") return undefined;
  if (typeof value === "object") {
    try { return JSON.stringify(value); } catch { return undefined; }
  }
  return String(value);
}

/** Format a scalar for a normal field without leaking object JSON into cards. */
export function formatText(value: unknown): string {
  if (absent(value)) return MISSING_LABEL;
  if (Array.isArray(value)) return value.map(formatText).join("、") || MISSING_LABEL;
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    for (const name of ["message", "summary", "reason", "error", "text"]) {
      if (typeof record[name] === "string" && !absent(record[name])) return String(record[name]);
    }
    return Object.keys(record).length ? "已提供详细信息（详情见提示）" : MISSING_LABEL;
  }
  return String(value);
}

/**
 * Format an ISO timestamp in the browser's local timezone.  Seconds and the
 * original offset are intentionally omitted from the normal card; callers can
 * use rawValue(value) for a title/details view.
 */
export function formatLocalTime(value: unknown): string {
  if (absent(value)) return MISSING_LABEL;
  const source = String(value);
  const date = new Date(source);
  if (Number.isNaN(date.valueOf())) return source;
  try {
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: "short",
      timeStyle: "short",
    }).format(date);
  } catch {
    return date.toLocaleString(undefined, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  }
}

function numberText(value: unknown): string {
  if (typeof value === "number" && Number.isFinite(value)) return value.toLocaleString();
  return formatText(value);
}

function durationSeconds(value: unknown): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return formatText(value);
  const seconds = Math.max(0, Math.round(value));
  const days = Math.floor(seconds / 86400), hours = Math.floor((seconds % 86400) / 3600), minutes = Math.floor((seconds % 3600) / 60), remainder = seconds % 60;
  return [days ? `${days} 天` : "", hours ? `${hours} 小时` : "", minutes ? `${minutes} 分钟` : "", remainder ? `${remainder} 秒` : ""].filter(Boolean).join(" ") || "0 秒";
}

/** Durations are scheduler wall-clock values, not local timestamps. */
export function formatDuration(value: unknown): string {
  if (absent(value)) return MISSING_LABEL;
  if (typeof value === "number") return durationSeconds(value);
  const text = String(value);
  if (text.toUpperCase() === "UNLIMITED") return "不限时";
  const match = /^(?:(\d+)-)?(\d+):(\d{2}):(\d{2})$/.exec(text);
  if (!match) return text;
  return durationSeconds(Number(match[1] || 0) * 86400 + Number(match[2]) * 3600 + Number(match[3]) * 60 + Number(match[4]));
}

export function formatSource(value: unknown): string {
  const label = { recorded_task_authority: "任务记录", recorded_observation: "调度器采样记录", scontrol: "Slurm 实时查询", sacct: "Slurm 作业账单", "scontrol/sacct": "Slurm 查询" }[String(value)];
  return label || formatText(value);
}

const RESOURCE_LABELS: Record<string, string> = {
  nodes: "节点",
  max_nodes: "最多节点数",
  node_count: "节点数",
  ntasks: "任务数",
  tasks: "任务数",
  max_ntasks: "最多任务数",
  cpus: "CPU",
  cores: "CPU 核数",
  max_cpus: "最多 CPU",
  cpus_per_task: "每任务 CPU",
  memory: "内存",
  memory_mb: "内存",
  mem_mb: "内存",
  mem: "内存",
  ram: "内存",
  gpus: "GPU",
  ngpus: "GPU",
  partition: "分区",
  queue: "队列",
  walltime: "时限",
  time_limit: "时限",
  walltime_minutes: "时限",
  time_limit_minutes: "时限",
  walltime_seconds: "时限",
  max_walltime_seconds: "最长时限",
  max_walltime_minutes: "最长时限",
  max_walltime: "最长时限",
  max_rss: "峰值内存",
  total_cpu: "CPU 总用时",
};

function resourceValue(name: string, value: unknown): string {
  if (name === "walltime_seconds" || name === "max_walltime_seconds") return durationSeconds(value);
  if (["walltime_minutes", "time_limit_minutes", "max_walltime_minutes"].includes(name)) {
    return typeof value === "number" && Number.isFinite(value) ? durationSeconds(value * 60) : formatText(value);
  }
  if (["walltime", "time_limit", "max_walltime", "total_cpu"].includes(name)) return formatDuration(value);
  if (["memory_mb", "mem_mb"].includes(name)) return `${numberText(value)} MB`;
  if (name === "memory" && typeof value === "string") {
    const match = /^(\d+(?:\.\d+)?[KMGT]?)([cn])$/i.exec(value);
    if (match) return `${match[1]} / ${match[2].toLowerCase() === "c" ? "CPU" : "节点"}`;
  }
  return ["nodes", "node_count", "ntasks", "tasks", "max_ntasks", "cpus", "cpus_per_task", "gpus", "ngpus"].includes(name)
    ? numberText(value)
    : formatText(value);
}

/** Render known resource fields as a compact human-readable summary. */
export function formatResource(value: unknown): string {
  if (value === null || absent(value)) return MISSING_LABEL;
  if (typeof value !== "object") return formatText(value);
  if (Array.isArray(value)) return value.map(item => formatResource(item)).filter(item => item !== MISSING_LABEL).join(" · ") || MISSING_LABEL;
  const entries: string[] = [];
  for (const [name, item] of Object.entries(value as Record<string, unknown>)) {
    if (absent(item)) continue;
    const container = { resources: "", requested: "申请", allocated: "分配", observed_usage: "用量", requested_resources: "申请", allocated_resources: "分配" }[name];
    if (container !== undefined && typeof item === "object") {
      const nested = formatResource(item);
      if (nested !== MISSING_LABEL) entries.push(container ? `${container}：${nested}` : nested);
      continue;
    }
    if (name === "whole_node" || name === "exclusive") {
      if (item === true) entries.push("独占节点");
      if (item === false) entries.push("共享节点");
      continue;
    }
    const label = RESOURCE_LABELS[name];
    if (!label) continue;
    entries.push(`${label} ${resourceValue(name, item)}`);
  }
  return entries.join(" · ") || (Object.keys(value).length ? "其他资源信息（详情见提示）" : MISSING_LABEL);
}

export function formatMonitor(value: unknown): string {
  if (!value || typeof value !== "object") return formatText(value);
  const monitor = value as Record<string, unknown>;
  const status = absent(monitor.status) ? undefined : formatStatus(monitor.status);
  const stale = monitor.stale === true ? "观察已过期" : monitor.stale === false ? "按最近采样" : undefined;
  const deadline = absent(monitor.deadline) ? undefined : `截至 ${formatLocalTime(monitor.deadline)}`;
  const parts = [status, stale, deadline].filter(Boolean);
  return parts.length ? parts.join(" · ") : "已记录监控信息";
}
