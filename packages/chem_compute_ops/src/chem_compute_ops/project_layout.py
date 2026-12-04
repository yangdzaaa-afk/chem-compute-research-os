"""The single shallow layout for MCP-owned project material.

Bindings use the daily-task store, so path allocation survives retries and process
restarts without another project database or per-event receipt files.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from contextlib import suppress
from contextvars import ContextVar
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest

LOCAL_DIRECTORIES = (
    "01_资料", "02_模型", "03_计算", "04_分析", "05_成果", "06_脚本", "回收站", ".chem-compute",
)
LOCAL_CHILDREN = {
    "01_资料": ("文献调研", "方法依据", "用户提供"),
    "05_成果": ("图表", "结构", "报告"),
    "06_脚本": ("建模", "数据处理", "绘图"),
}
REMOTE_DIRECTORIES = ("calculations", "analyses", "exports")
SCOPE = "project_layout"
SCHEMA = "chem.compute.project-layout.v1"
OBSERVATION_DIRECTORY = ContextVar("chem_compute_observation_directory", default=None)
PURPOSES = {
    "relax": "结构优化", "optimization": "结构优化", "geometry_optimization": "结构优化",
    "static": "静态计算", "single_point": "静态计算", "sp": "单点计算",
    "scf": "SCF", "md": "分子动力学", "aimd": "分子动力学",
    "neb": "反应路径", "opt": "结构优化", "freq": "频率计算", "opt_freq": "优化频率",
}


def replace_text(path: Any, text: Any) -> None:
    """Publish a changed current document; historical evidence is never edited."""
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".chem-update-", delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def project_key(arguments: dict[str, Any], component: str="bindings") -> Any:
    root = Path(arguments["project_root"]).expanduser().resolve()
    digest = hashlib.sha256(str(root).encode()).hexdigest()
    return DurableStateKey(scope=SCOPE, entity_id=digest + ":" + component)


def layout_state(arguments: dict[str, Any], component: str="bindings", *, read_only: bool=False) -> Any:
    from chem_compute_ops.project_task_store import _task_authority_available, _task_authority_store

    key = project_key(arguments, component)
    if read_only:
        from chem_compute_ops.project_authorization import AuthorizationTicketRootPolicyError

        try:
            if not _task_authority_available(arguments):
                return None, key, None
        except AuthorizationTicketRootPolicyError as exc:
            if exc.code == "evidence_root_not_configured":
                return None, key, None
            raise
    if read_only:
        backend = _task_authority_store(arguments, read_only=True)
    else:
        from chem_compute_ops._file_lock import project_file_lock
        from chem_compute_ops.project_authorization import configured_authorization_context

        evidence = Path(configured_authorization_context(arguments)["evidence_root"])
        # Serialize first-open DDL for sessions adopting the same new project.
        # Allocation itself still uses the store's existing compare-and-set.
        with project_file_lock(evidence / "layout-store"):
            backend = _task_authority_store(arguments)
    return backend, key, backend.read(key)


def save_layout_state(backend: Any, key: Any, current: Any, payload: dict[str, Any]) -> Any:
    receipt = backend.compare_and_set(
        DurableStateWriteRequest(
            key=key, schema_ref=SCHEMA, expected_revision=current.revision if current else 0,
            payload=payload, recorded_at=datetime.now(UTC),
        ), retain_history=False,
    )
    return receipt.status.value != "conflict"


def directory_path(root: Any, value: Any, *, role: Any=None, remote: bool=False) -> Any:
    """Check directory depth at allocation and creation, including hidden paths."""
    cls = PurePosixPath if remote else Path
    base = cls(root)
    raw = cls(value)
    if ".." in raw.parts:
        raise ValueError("layout_parent_traversal_forbidden")
    path = raw if raw.is_absolute() else base / raw
    if not remote:
        # A project path may not escape through an existing symlink either.
        base = Path(base).resolve()
        for parent in (path, *path.parents):
            if parent == base:
                break
            if parent.is_symlink():
                raise ValueError("layout_symlink_directory_forbidden")
        path = Path(path).resolve()
    try:
        parts = path.relative_to(base).parts
    except ValueError as exc:
        raise ValueError("layout_path_outside_project") from exc
    if not parts or len(parts) > 3:
        raise ValueError("layout_directory_depth_exceeded")
    allowed = REMOTE_DIRECTORIES if remote else LOCAL_DIRECTORIES
    if parts[0] not in allowed or (role and parts[0] != role):
        raise ValueError("layout_directory_role_invalid")
    return path


def material_path(root: Any, value: Any, *, remote: bool=False) -> Any:
    cls = PurePosixPath if remote else Path
    path = cls(value)
    if not path.is_absolute():
        path = cls(root) / path
    directory_path(root, path.parent, remote=remote)
    if not remote and "回收站" in path.relative_to(Path(root).resolve()).parts:
        raise ValueError("recycled_material_not_an_input")
    return path


def run_path(root: Any, value: Any, *, remote: bool=False) -> Any:
    path = directory_path(root, value, role="calculations" if remote else "03_计算", remote=remote)
    parts = path.relative_to(PurePosixPath(root) if remote else Path(root).resolve()).parts
    readable_base(path.name)
    if len(parts) != 2 or re.search(r"_\d{2,}$", path.name) is None:
        raise ValueError("readable_sibling_run_name_required")
    return path


def remote_directory_commands(root: Any) -> Any:
    from chem_compute_core.runtime_support import quote_linux

    lines = []
    for role in REMOTE_DIRECTORIES:
        path = quote_linux(str(directory_path(root, role, remote=True)))
        lines.extend([f"test ! -L {path}", f"mkdir -p -- {path}"])
    return lines


def readable_base(value: Any) -> Any:
    value = re.sub(r"(?:^|[_-])(?:[0-9a-f]{20,}|20\d{6}(?:[_-]?\d{6})?)(?=$|[_-])", "", value)
    value = re.sub(r"^(?:[TAM]\d+)[_-]+", "", value, flags=re.I)
    value = re.sub(r"[_-](?:版本)?\d{1,3}$", "", value)
    value = re.sub(r"[\s-]+", "_", value.strip()).strip("_.")
    if (
        not value or len(value) > 150 or not re.fullmatch(r"[\w.]+", value)
        or re.fullmatch(r"[TAM]\d+", value, re.I)
        or re.search(r"final_final|restart_fix_new", value, re.I)
    ):
        raise ValueError("human_readable_name_required")
    return value


def run_names(arguments: dict[str, Any]) -> Any:
    base = readable_base(str(arguments.get("display_name") or arguments.get("logical_task_id")
                             or arguments.get("task_id") or ""))
    purpose = str(arguments.get("task_family") or "calculation")
    if not arguments.get("display_name") and not any(
        part in base.lower() for part in (*PURPOSES, *PURPOSES.values(), "计算", "优化")
    ):
        base += "_" + PURPOSES.get(purpose, purpose)
    remote = arguments.get("remote_name")
    if remote:
        remote = readable_base(str(remote))
        if not remote.isascii():
            raise ValueError("remote_name_must_be_english")
    elif base.isascii():
        remote = base
    else:
        # A supplied English task identity is a stable source, not a translation.
        task = str(arguments.get("logical_task_id") or arguments.get("task_id") or "")
        if task.isascii():
            remote = readable_base(task)
            if not any(word in remote.lower() for word in PURPOSES):
                remote += "_" + purpose
    return base, remote


def _remote_path_key(target: Any, path: Any) -> Any:
    if not path:
        return None
    target = str(target or "").strip()
    if target:
        from chem_compute_core.runtime_support import normalize_remote_target

        target = normalize_remote_target(target)
    return target, PurePosixPath(path).as_posix()


def _assert_remote_path_available(
    bindings: Any, identity: Any, *, target: Any, path: Any, path_field: str="remote_workdir", name_field: str="remote_name"
) -> None:
    candidate = _remote_path_key(target, path)
    if candidate is None:
        return
    basename = PurePosixPath(path).name
    for owner, item in bindings.items():
        if owner == identity:
            continue
        existing_path = item.get(path_field)
        if existing_path:
            existing = _remote_path_key(item.get("remote_target", target), existing_path)
            if existing == candidate:
                raise ValueError("layout_remote_path_owned_by_another_task")
        elif item.get(name_field) == basename:
            # Older bindings do not include target/root identity. Reserve their
            # basename conservatively rather than risk attaching two tasks to it.
            raise ValueError("layout_legacy_remote_name_collision_requires_review")


def allocate_run(arguments: dict[str, Any], *, persist: bool=True, read_authority: bool=True, revise_remote: bool=False) -> Any:
    root = Path(arguments["project_root"]).resolve()
    identity = str(arguments["task_id"])
    local_base, remote_base = run_names(arguments)
    for _ in range(20):
        if not persist and not read_authority:
            backend, key, current = None, None, None
        else:
            backend, key, current = layout_state(arguments, read_only=not persist)
        bindings = deepcopy(current.payload if current else {"runs": {}, "analyses": {}})
        if identity in bindings["runs"]:
            item = bindings["runs"][identity]
            if arguments.get("display_name") and readable_base(str(arguments["display_name"])) != item["display_name"]:
                raise ValueError("layout_display_name_already_bound")
            supplied = arguments.get("workdir") or arguments.get("local_bundle_dir")
            if supplied and str(directory_path(root, supplied, role="03_计算")) != item["local"]:
                raise ValueError("layout_run_path_already_bound")
            if arguments.get("remote_workdir"):
                remote_path = str(PurePosixPath(arguments["remote_workdir"]))
                if revise_remote:
                    _assert_remote_path_available(
                        bindings["runs"], identity, target=arguments.get("target"), path=remote_path,
                    )
                    item.update(
                        remote_name=PurePosixPath(remote_path).name,
                        remote_workdir=remote_path,
                        remote_target=str(arguments.get("target") or ""),
                    )
                    if persist and not save_layout_state(backend, key, current, bindings):
                        continue
                elif PurePosixPath(remote_path).name != item.get("remote_name"):
                    raise ValueError("layout_remote_name_already_bound")
                bound_path = item.get("remote_workdir")
                if bound_path and _remote_path_key(
                    item.get("remote_target"), bound_path
                ) != _remote_path_key(arguments.get("target"), arguments["remote_workdir"]):
                    raise ValueError("layout_remote_path_already_bound")
            return item
        used = {Path(item["local"]).name for item in bindings["runs"].values()}
        used.update(p.name for p in (root / "03_计算").glob("*"))
        sequence = 1
        remote_used = {x.get("remote_name") for x in bindings["runs"].values()}
        while f"{local_base}_{sequence:02d}" in used or (remote_base and f"{remote_base}_{sequence:02d}" in remote_used):
            sequence += 1
        item = {
            "local": str(root / "03_计算" / f"{local_base}_{sequence:02d}"),
            "remote_name": f"{remote_base}_{sequence:02d}" if remote_base else None,
            "display_name": local_base, "sequence": sequence,
        }
        supplied = arguments.get("workdir") or arguments.get("local_bundle_dir")
        if supplied:
            item["local"] = str(directory_path(root, supplied, role="03_计算"))
            if any(item["local"] == x["local"] for x in bindings["runs"].values()):
                raise ValueError("layout_run_path_owned_by_another_task")
        if arguments.get("remote_workdir"):
            item["remote_name"] = PurePosixPath(arguments["remote_workdir"]).name
            item["remote_workdir"] = str(PurePosixPath(arguments["remote_workdir"]))
            item["remote_target"] = str(arguments.get("target") or "")
            _assert_remote_path_available(
                bindings["runs"], identity, target=arguments.get("target"),
                path=item["remote_workdir"],
            )
        elif arguments.get("remote_root") and item.get("remote_name"):
            item["remote_workdir"] = str(
                PurePosixPath(arguments["remote_root"]) / "calculations" / item["remote_name"]
            )
            item["remote_target"] = str(arguments.get("target") or "")
            _assert_remote_path_available(
                bindings["runs"], identity, target=arguments.get("target"),
                path=item["remote_workdir"],
            )
        directory_path(root, item["local"], role="03_计算")
        bindings["runs"][identity] = item
        if not persist or save_layout_state(backend, key, current, bindings):
            return item
    raise ValueError("layout_allocation_conflict")


def ensure_project(root: Any) -> None:
    root = Path(root).resolve()
    for name in LOCAL_DIRECTORIES:
        directory_path(root, name).mkdir(exist_ok=True)
    for name, children in LOCAL_CHILDREN.items():
        for child in children:
            directory_path(root, Path(name) / child).mkdir(exist_ok=True)
    overview = root / "00_项目概览.md"
    if not overview.exists():
        from chem_compute_core.file_output import write_new_bytes

        with suppress(FileExistsError):
            write_new_bytes(overview, (f"# {root.name}\n\n文献 PDF 由 Zotero 管理, 项目保存引用与链接。\n").encode())


def bind_project_paths(arguments: dict[str, Any], *, action: Any, record: Any=None, persist: bool=True, read_authority: bool=True) -> Any:
    """New writes follow the layout; old jobs remain observable during migration."""
    args = dict(arguments)
    root = Path(args["project_root"]).resolve()
    existing = record or {}
    observing = action not in {"prepare", "submit"}
    if existing and observing:
        return args
    for key in ("workdir", "local_bundle_dir"):
        if args.get(key):
            args[key] = str(run_path(root, args[key]))
    if args.get("workdir") and args.get("local_bundle_dir") and args["workdir"] != args["local_bundle_dir"]:
        raise ValueError("one_run_directory_required")
    if args.get("remote_root") and args.get("remote_workdir") and args.get("backend") != "local":
        try:
            run_path(args["remote_root"], args["remote_workdir"], remote=True)
        except ValueError as exc:
            # SSH fallback and older project records may legitimately point at
            # a deeper or differently named directory.  Keep the strict
            # shallow layout for new allocations, but allow an explicitly
            # selected historical path when it remains below this call's
            # remote root.  Root containment is the safety boundary; the
            # remote workdir itself is never accepted outside that boundary.
            from chem_compute_core.runtime_support import remote_read_path_blocker

            if str(exc) == "layout_path_outside_project":
                blocker = remote_read_path_blocker(
                    str(args["remote_workdir"]), remote_root=str(args["remote_root"])
                )
                if blocker:
                    raise ValueError(blocker) from exc
            if str(exc) not in {
                "layout_directory_depth_exceeded",
                "layout_directory_role_invalid",
                "readable_sibling_run_name_required",
            } or remote_read_path_blocker(
                str(args["remote_workdir"]), remote_root=str(args["remote_root"])
            ):
                raise
    revise_remote = bool(
        action == "prepare" and args.get("input_revision_reason") and existing
        and not existing.get("job_ids") and not existing.get("submission_uncertain")
    )
    binding = allocate_run(
        args, persist=persist, read_authority=read_authority, revise_remote=revise_remote,
    )
    for key in ("workdir", "local_bundle_dir"):
        if args.get(key):
            run_path(root, args[key])
        elif key == "workdir":
            args[key] = binding["local"]
    if args.get("remote_root") and args.get("backend") != "local":
        if args.get("remote_workdir"):
            try:
                run_path(args["remote_root"], args["remote_workdir"], remote=True)
            except ValueError as exc:
                from chem_compute_core.runtime_support import remote_read_path_blocker

                if str(exc) == "layout_path_outside_project":
                    blocker = remote_read_path_blocker(
                        str(args["remote_workdir"]), remote_root=str(args["remote_root"])
                    )
                    if blocker:
                        raise ValueError(blocker) from exc
                if str(exc) not in {
                    "layout_directory_depth_exceeded",
                    "layout_directory_role_invalid",
                    "readable_sibling_run_name_required",
                } or remote_read_path_blocker(
                    str(args["remote_workdir"]), remote_root=str(args["remote_root"])
                ):
                    raise
        elif binding.get("remote_name"):
            args["remote_workdir"] = str(PurePosixPath(args["remote_root"]) / "calculations" / binding["remote_name"])
        else:
            raise ValueError("stable_english_remote_name_required")
    args.setdefault("display_name", binding["display_name"])
    args.setdefault("remote_name", binding["remote_name"])
    if persist:
        ensure_project(root)
    return args


def analysis_request_key(source: Any, parameters: dict[str, Any]) -> Any:
    return hashlib.sha256(json.dumps([source, parameters], sort_keys=True).encode()).hexdigest()


def analysis_directory(arguments: dict[str, Any], *, persist: bool=True, remote: bool=False) -> Any:
    root = Path(arguments["project_root"]).resolve()
    parameters = {k: v for k, v in arguments.items() if k.startswith(("analysis_", "dos_", "rdf_", "msd_"))}
    source = {k: arguments.get(k) for k in ("task_id", "remote_workdir", "log_path", "vasp_output_dir", "parser")}
    from chem_compute_ops.project_task_store import latest_task

    record = latest_task(arguments) or {}
    source["input_identity"] = record.get("input_identity", {})
    source["calculation_id"] = record.get("calculation_id")
    digest = analysis_request_key(source, parameters)
    base = readable_base(str(arguments.get("analysis_name") or arguments.get("display_name")
                             or arguments["task_id"]))
    base += "_" + str(arguments.get("analysis_kind") or "结果分析")
    for _ in range(20):
        backend, key, current = layout_state(arguments, read_only=not persist)
        bindings = deepcopy(current.payload if current else {"runs": {}, "analyses": {}})
        if digest in bindings["analyses"]:
            item = bindings["analyses"][digest]
            if remote and not item.get("remote"):
                english = run_names(arguments)[1]
                if not english:
                    raise ValueError("stable_english_remote_name_required")
                version = re.search(r"版本(\d+)$", item["local"])
                item["remote"] = str(directory_path(arguments["remote_root"],
                    f"analyses/{english}_{arguments.get('analysis_kind') or 'analysis'}_{int(version[1]) if version else 1:02d}",
                    role="analyses", remote=True))
                item["remote_target"] = str(arguments.get("target") or "")
                item["remote_root"] = str(PurePosixPath(arguments["remote_root"]))
                _assert_remote_path_available(
                    bindings["analyses"], digest, target=arguments.get("target"),
                    path=item["remote"], path_field="remote", name_field="",
                )
                if persist and not save_layout_state(backend, key, current, bindings):
                    continue
            elif remote and item.get("remote"):
                requested_key = _remote_path_key(arguments.get("target"), item["remote"])
                bound_key = _remote_path_key(item.get("remote_target", arguments.get("target")), item["remote"])
                if requested_key != bound_key:
                    raise ValueError("layout_analysis_remote_binding_conflict")
            return PurePosixPath(item["remote"]) if remote else Path(item["local"])
        used = {Path(x["local"]).name for x in bindings["analyses"].values()}
        used.update(p.name for p in (root / "04_分析").glob("*"))
        n = 1
        english = run_names(arguments)[1] if arguments.get("remote_root") else None
        remote_path = None
        while True:
            local_name_used = f"{base}_版本{n:02d}" in used
            if english:
                remote_path = str(directory_path(
                    arguments["remote_root"],
                    f"analyses/{english}_{arguments.get('analysis_kind') or 'analysis'}_{n:02d}",
                    role="analyses", remote=True,
                ))
                try:
                    _assert_remote_path_available(
                        bindings["analyses"], digest, target=arguments.get("target"),
                        path=remote_path, path_field="remote", name_field="",
                    )
                    remote_path_used = False
                except ValueError as exc:
                    if str(exc) != "layout_remote_path_owned_by_another_task":
                        raise
                    remote_path_used = True
            else:
                remote_path_used = False
            if not local_name_used and not remote_path_used:
                break
            n += 1
        path = directory_path(root, Path("04_分析") / f"{base}_版本{n:02d}", role="04_分析")
        entry: dict[str, Any] = {"local": str(path), "sources": source, "parameters": parameters}
        if remote_path:
            if not english:
                raise ValueError("stable_english_remote_name_required")
            entry.update(
                remote=remote_path,
                remote_target=str(arguments.get("target") or ""),
                remote_root=str(PurePosixPath(arguments["remote_root"])),
            )
        bindings["analyses"][digest] = entry
        if not persist or save_layout_state(backend, key, current, bindings):
            return PurePosixPath(entry["remote"]) if remote else path
    raise ValueError("layout_allocation_conflict")


def recovery_paths(source: Any, arguments: dict[str, Any]) -> Any:
    args = {**source, "task_id": arguments["new_task_id"]}
    args.setdefault("display_name", run_names(source)[0])
    for name in ("workdir", "local_bundle_dir", "remote_workdir", "job_id", "job_ids"):
        args.pop(name, None)
    if arguments.get("new_remote_workdir"):
        args["remote_workdir"] = arguments["new_remote_workdir"]
    return bind_project_paths(args, action="prepare", persist=arguments.get("execute") is True)


def next_stage_paths(source: Any, arguments: dict[str, Any], stage: Any) -> Any:
    args = dict(source)
    previous = str(args.get("task_family") or "")
    name = str(args.get("display_name") or run_names(source)[0])
    old_purpose = PURPOSES.get(previous, previous)
    new_purpose = PURPOSES.get(stage, stage)
    if old_purpose and name.endswith("_" + old_purpose):
        name = name[:-len(old_purpose)] + new_purpose
    else:
        name += "_" + new_purpose
    args["display_name"] = name
    english = readable_base(str(args.get("remote_name") or source["task_id"]))
    if previous and english.endswith("_" + previous):
        english = english[:-len(previous)] + stage
    else:
        english += "_" + stage
    args["remote_name"] = english
    args["task_family"] = stage
    return recovery_paths(args, arguments)


def _update_overview_locked(arguments: dict[str, Any]) -> Any:
    """Replace only the machine-owned block, preserving all human prose."""
    from chem_compute_ops.project_task_store import (
        _task_authority_available,
        read_task_authority_scope,
        task_recovery_card,
    )

    root = Path(arguments["project_root"]).resolve()
    ensure_project(root)
    try:
        task_store_available = _task_authority_available(arguments)
    except ValueError:
        task_store_available = False
    entries = read_task_authority_scope(arguments, limit=10000, read_only=True) if task_store_available else []
    records = [item["payload"]["record"] for item in entries
               if isinstance(item["payload"].get("record"), dict)]
    ended = [r for r in records if r.get("scheduler_terminal_confirmed")]
    recent_record: dict[str, Any] = max(ended, key=lambda r: r["recorded_at_ns"], default={})
    recent = recent_record.get("task_id")
    begin, end = "<!-- chem-compute:begin -->", "<!-- chem-compute:end -->"
    from chem_compute_ops.research_plan_store import ResearchPlanStore, objective_card

    def cell(value: Any) -> Any:
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = [begin, "## 科研目标", ""]
    for objective in ResearchPlanStore(root).list_objectives():
        card = objective_card(objective)
        lines.extend([
            f"### {cell(objective['user_goal_summary'])}", "",
            f"目标引用: `{objective['objective_ref']}`; 修订: {objective['goal_revision']}; 状态: {objective['objective_status']}",
            f"当前计划: `{objective['active_plan_id']}`", "",
            "| 分支 | 问题 | 深度 | 状态 | 已有回答与证据 | 剩余缺口 |",
            "|---|---|---|---|---|---|",
        ])
        for branch in objective["scope_manifest"]["branches"]:
            state = objective["branch_states"][branch["branch_ref"]]
            lines.append("| " + " | ".join(cell(value) for value in (
                branch["branch_ref"], branch["question"], branch.get("depth", "待解释"),
                state["status"], {"conclusion": state.get("conclusion"), "evidence_refs": state.get("evidence_refs"),
                                  "tasks": state.get("task_evidence", {})},
                state.get("remaining_gaps", []),
            )) + " |")
        lines.extend([
            "", "未覆盖范围: " + cell(objective["scope_manifest"].get("uncovered_scope", [])),
            "具体阻碍: " + cell(objective["scope_manifest"].get("blocking_unknowns", [])),
            "总目标下一步: " + card["next_action"],
            f"完整详情: `chem_compute_research_list_plans(project_root={root}, objective_ref={objective['objective_ref']})`", "",
        ])
    lines.extend(["## 计算状态", "", "| 任务 | 当前运行 | 最近结束 | 已验收可复用 | 目标/分支/问题 | 作业号 |", "|---|---|---|---|---|---|"])
    for record in sorted(records, key=lambda r: r["task_id"]):
        card = task_recovery_card(record)
        stage = card.get("stage", "unknown")
        context = record.get("context", {})
        name = str(context.get("display_name") or card.get("task_id", "")).replace("|", "\\|")
        lines.append(f"| {name} | {stage if stage in {'prepared', 'submitted', 'running'} else '—'} | "
                     f"{stage if record['task_id'] == recent else '—'} | "
                     f"{'是' if stage == 'scientifically_qualified' else '未验收'} | "
                     f"{cell(card.get('objective_ref', 'legacy_unbound'))} / {cell(card.get('branch_ref', ''))} / {cell(card.get('research_question_ref', ''))} | {cell(card['job_ids'])} |")
    lines.extend(["", "编号表示运行次序; 有效结果以任务验收记录为准。", end])
    path = root / "00_项目概览.md"
    original = text = path.read_text(encoding="utf-8")
    block = "\n".join(lines)
    marker = "<!-- chem-compute:projection-sha256 "
    digest = hashlib.sha256(block.encode("utf-8")).hexdigest()
    block = block.replace(end, marker + digest + " -->\n" + end)
    if begin in text and end in text:
        old = text[text.index(begin):text.index(end) + len(end)]
        match = re.search(re.escape(marker) + r"([a-f0-9]{64}) -->\n", old)
        if match:
            old_content = old[:match.start()] + old[match.end():]
            if hashlib.sha256(old_content.encode("utf-8")).hexdigest() != match[1]:
                raise ValueError("project_overview_human_revision_requires_sync")
        else:
            # An older unsigned block may contain user instructions. Retain it
            # outside the new projection once, rather than silently lose words.
            text = text[:text.index(begin)] + "\n历史概览内容 (供核对人工修订):\n\n" + old.replace(begin, "").replace(end, "") + "\n" + text[text.index(begin):]
        text = text[:text.index(begin)] + block + text[text.index(end) + len(end):]
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    if text != original:
        replace_text(path, text)


def update_overview(arguments: dict[str, Any]) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    # Goals exist before the first task or execution evidence configuration.
    with ResearchPlanStore(arguments["project_root"]).execution_lock("research-plan.overview"):
        _update_overview_locked(arguments)
