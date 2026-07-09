from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESIGN_ROOT = Path(r"D:\SYSTEM\Desktop\ChemCompute_终态设计文档树")
DESIGN_QUEUE_REL = Path("08_实施规格") / "IMPLEMENTATION_QUEUE.yaml"
OUTPUT_MD = ROOT / "docs" / "execution" / "AGENT_TASK_QUEUE.md"
OUTPUT_JSON = ROOT / "docs" / "execution" / "AGENT_TASK_QUEUE.json"
FULL_OUTPUT_MD = ROOT / "docs" / "execution" / "AGENT_FULL_IMPLEMENTATION_TASKS.md"
FULL_OUTPUT_JSON = ROOT / "docs" / "execution" / "AGENT_FULL_IMPLEMENTATION_TASKS.json"

DONE_STATUSES = {
    "completed",
    "completed_task",
    "fixture_validated_local_implementation",
    "promoted",
    "rejected",
}
TODO_STATUSES = {
    "planned_not_implemented",
    "ready",
    "implementation_ready",
    "integration_ready",
    "closed_loop_verification_ready",
    "in_progress",
}


def load_design_queue(design_root: Path) -> dict[str, Any]:
    queue_path = design_root / DESIGN_QUEUE_REL
    if not queue_path.exists():
        raise FileNotFoundError(f"design queue not found: {queue_path}")
    with queue_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data.get("tasks"), list):
        raise ValueError(f"design queue has no tasks list: {queue_path}")
    data["_source_path"] = str(queue_path)
    return data


def load_doc_index(design_root: Path) -> dict[str, Any]:
    index_path = design_root / "DOC_INDEX.yaml"
    if not index_path.exists():
        return {"documents": [], "_source_path": str(index_path)}
    with index_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    documents = data.get("documents")
    if not isinstance(documents, list):
        data["documents"] = []
    data["_source_path"] = str(index_path)
    return data


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def text_list(value: Any) -> list[str]:
    return [str(item) for item in as_list(value)]


def rel_path(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def status_bucket(status: str) -> str:
    if status in DONE_STATUSES:
        return "done"
    if status in TODO_STATUSES:
        return "todo"
    return "unknown"


def dependency_ids(task: dict[str, Any]) -> list[str]:
    gate = task.get("dependency_gate") or {}
    if not isinstance(gate, dict):
        return []
    return text_list(gate.get("required_upstream"))


def summarize_refs(refs: Any, key: str) -> list[str]:
    result: list[str] = []
    for ref in as_list(refs):
        if isinstance(ref, dict):
            value = ref.get(key)
            if value:
                result.append(str(value))
        elif ref:
            result.append(str(ref))
    return result


def compile_tasks(queue: dict[str, Any]) -> list[dict[str, Any]]:
    source_tasks = sorted(queue["tasks"], key=lambda item: int(item.get("order", 0)))
    status_by_capability = {
        str(task.get("capability_id")): str(task.get("status", "unknown"))
        for task in source_tasks
        if task.get("capability_id")
    }
    compiled: list[dict[str, Any]] = []
    for task in source_tasks:
        deps = dependency_ids(task)
        missing_deps = [
            dep
            for dep in deps
            if status_bucket(status_by_capability.get(dep, "unknown")) != "done"
        ]
        compiled.append(
            {
                "order": int(task.get("order", 0)),
                "batch_group": int(task.get("parallel_group", 0) or 0),
                "task_id": str(task.get("task_id", "")),
                "slice_id": str(task.get("slice_id", "")),
                "capability_id": str(task.get("capability_id", "")),
                "owner_package": str(task.get("owner_package", "")),
                "status": str(task.get("status", "unknown")),
                "status_bucket": status_bucket(str(task.get("status", "unknown"))),
                "dependency_ids": deps,
                "dependency_ready": not missing_deps,
                "missing_dependencies": missing_deps,
                "target_files": text_list(task.get("target_files")),
                "tests": text_list(task.get("tests")),
                "fixtures": text_list(task.get("fixtures")),
                "required_command": str(task.get("required_command", "")),
                "required_classes": text_list(task.get("required_classes")),
                "required_functions": [
                    str(item.get("name", item)) if isinstance(item, dict) else str(item)
                    for item in as_list(task.get("required_functions"))
                ],
                "expected_outputs": text_list(task.get("expected_outputs")),
                "stop_conditions": text_list(task.get("stop_conditions")),
                "forbidden_side_effects": text_list(task.get("forbidden_side_effects")),
                "legacy_anchor_ids": summarize_refs(task.get("legacy_anchors"), "anchor_id"),
                "oss_reference_ids": summarize_refs(task.get("oss_refs"), "oss_reference_id"),
                "slice_card": str(task.get("slice_card", "")),
                "codex_prompt": str(task.get("codex_prompt", "")),
                "acceptance_matrix_ref": str(task.get("acceptance_matrix_ref", "")),
                "local_result_boundary": str(task.get("local_result_boundary", "")),
            }
        )
    return compiled


def owner_from_path(path: str, indexed_owner: str = "") -> str:
    if indexed_owner and indexed_owner != "cross_package":
        return indexed_owner
    path_obj = Path(path)
    text = path_obj.with_suffix("").as_posix().lower()
    if "vasp" in text:
        return "chem_compute_vasp"
    if "gaussian" in text:
        return "chem_compute_gaussian"
    if "/md" in text or "md_" in text or "md-" in text or "分子动力学" in path:
        return "chem_compute_md"
    if "ml" in text or "机器学习" in path:
        return "chem_compute_ml"
    if "文献" in path or "知识" in path or "source" in text:
        return "chem_compute_lit/chem_compute_knowledge"
    if "web" in text or "api" in text or "cli" in text or "命令" in path:
        return "chem_compute_cli"
    if "执行" in path or "修复" in path or "调度" in path:
        return "chem_compute_ops"
    if "控制" in path or "编排" in path or "campaign" in text or "科研" in path:
        return "chem_compute_campaign"
    if "治理" in path or "附录" in path or "总览" in path:
        return "cross_package"
    return indexed_owner or "chem_compute_core"


def implementation_action(path: str, title: str, owner: str) -> str:
    text = f"{path} {title}"
    if "字段" in text or "DTO" in text or "payload" in text or "对象" in text:
        return "implement_or_verify_schema_models_and_projection_fields"
    if "状态" in text or "状态机" in text:
        return "implement_or_verify_state_machine_and_status_events"
    if "任务链" in text or "完整任务链" in text:
        return "implement_or_verify_end_to_end_workflow_nodes"
    if "失败" in text or "恢复" in text or "修复" in text:
        return "implement_or_verify_failure_recovery_and_reentry"
    if "授权" in text or "审批" in text or "门禁" in text:
        return "implement_or_verify_authorization_and_gate_contracts"
    if "示例" in text or "样例" in text or "fixture" in text.lower():
        return "materialize_or_verify_fixtures_and_example_payloads"
    if "旧" in text or "legacy" in text.lower():
        return "map_legacy_behavior_to_current_owner_without_import_bridge"
    if "oss" in text.lower() or "开源" in text:
        return "record_or_verify_official_oss_reuse_decisions"
    if "接口" in text or "api" in text.lower() or "web" in text.lower() or "cli" in text.lower():
        return "implement_or_verify_user_facing_interface_surface"
    if owner == "cross_package":
        return "route_design_constraints_to_owned_capability_tasks"
    return "implement_or_verify_design_contract_in_owner_package"


def acceptance_for_task(action: str, precision_tasks: list[dict[str, Any]]) -> str:
    if precision_tasks:
        commands = sorted({task["required_command"] for task in precision_tasks if task["required_command"]})
        if commands:
            return "; ".join(commands[:3])
    if "schema" in action:
        return "focused model/contract tests plus python tools/verify_repo_contracts.py"
    if "fixture" in action:
        return "fixture replay or schema validation plus python tools/verify_repo_contracts.py"
    if "oss" in action or "legacy" in action:
        return "ledger or source decision check plus python tools/verify_repo_contracts.py"
    return "focused touched tests plus python tools/verify_repo_contracts.py"


def parse_markdown_headings(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    headings: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        match = re.match(r"^(#{2,3})\s+(.+?)\s*$", line)
        if not match:
            continue
        title = match.group(2).strip()
        if title:
            headings.append(
                {"level": len(match.group(1)), "title": title, "line": line_no}
            )
    return headings


def filesystem_design_docs(design_root: Path) -> dict[str, Path]:
    suffixes = {".md", ".yaml", ".yml"}
    return {
        rel_path(path, design_root): path
        for path in design_root.rglob("*")
        if path.is_file() and path.suffix.lower() in suffixes
    }


def related_precision_tasks(
    doc: dict[str, Any],
    precision_tasks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    capabilities = set(text_list(doc.get("capability_refs")))
    slices = set(text_list(doc.get("slice_refs")))
    path = str(doc.get("path") or "")
    title = str(doc.get("title") or "")
    related: list[dict[str, Any]] = []
    for task in precision_tasks:
        if task["capability_id"] in capabilities or task["slice_id"] in slices:
            related.append(task)
            continue
        if task["slice_card"] and task["slice_card"].endswith(path):
            related.append(task)
            continue
        if task["slice_id"] and task["slice_id"].lower() in title.lower():
            related.append(task)
    return related


def build_full_payload(
    design_root: Path,
    precision_tasks: list[dict[str, Any]],
) -> dict[str, Any]:
    doc_index = load_doc_index(design_root)
    indexed_docs = {
        str(item.get("path")): dict(item)
        for item in doc_index.get("documents", [])
        if isinstance(item, dict) and item.get("path")
    }
    filesystem_docs = filesystem_design_docs(design_root)
    all_paths = sorted(set(indexed_docs) | set(filesystem_docs))

    document_tasks: list[dict[str, Any]] = []
    section_tasks: list[dict[str, Any]] = []
    for index, path in enumerate(all_paths, start=1):
        source_path = filesystem_docs.get(path)
        indexed = indexed_docs.get(path, {})
        if source_path and indexed:
            source_state = "indexed_present"
        elif source_path:
            source_state = "filesystem_only"
        else:
            source_state = "indexed_missing"
        title = str(indexed.get("title") or Path(path).stem)
        layer = str(indexed.get("layer") or Path(path).parts[0])
        owner = owner_from_path(path, str(indexed.get("owner", "")))
        action = implementation_action(path, title, owner)
        related = related_precision_tasks(indexed | {"path": path, "title": title}, precision_tasks)
        doc_task_id = f"DESIGN-DOC-{index:04d}"
        headings = parse_markdown_headings(source_path) if source_path and source_path.suffix.lower() == ".md" else []
        document_tasks.append(
            {
                "task_id": doc_task_id,
                "source_doc_id": str(indexed.get("doc_id", "")),
                "source_path": path,
                "source_state": source_state,
                "layer": layer,
                "title": title,
                "owner": owner,
                "action": action,
                "priority": str(indexed.get("chunk_priority", "P2")),
                "capability_refs": text_list(indexed.get("capability_refs")),
                "slice_refs": text_list(indexed.get("slice_refs")),
                "keywords": text_list(indexed.get("keywords"))[:12],
                "related_precision_tasks": [task["task_id"] for task in related],
                "section_task_count": len(headings),
                "acceptance": acceptance_for_task(action, related),
                "stop_conditions": [
                    "public_contract_change_without_registry_update",
                    "scientific_default_change_without_method_profile",
                    "authorization_or_real_compute_without_compute_record",
                    "legacy_or_oss_reuse_without_decision_record",
                ],
            }
        )
        for section_index, heading in enumerate(headings, start=1):
            section_tasks.append(
                {
                    "task_id": f"DESIGN-SEC-{len(section_tasks) + 1:05d}",
                    "parent_task_id": doc_task_id,
                    "source_path": path,
                    "line": heading["line"],
                    "level": heading["level"],
                    "title": heading["title"],
                    "owner": owner,
                    "action": implementation_action(path, heading["title"], owner),
                    "acceptance": acceptance_for_task(action, related),
                }
            )

    return {
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "source_doc_index": doc_index["_source_path"],
        "source_design_root": str(design_root),
        "document_task_count": len(document_tasks),
        "section_task_count": len(section_tasks),
        "precision_task_count": len(precision_tasks),
        "coverage": {
            "indexed_documents": len(indexed_docs),
            "filesystem_documents": len(filesystem_docs),
            "indexed_present": sum(1 for task in document_tasks if task["source_state"] == "indexed_present"),
            "filesystem_only": sum(1 for task in document_tasks if task["source_state"] == "filesystem_only"),
            "indexed_missing": sum(1 for task in document_tasks if task["source_state"] == "indexed_missing"),
        },
        "precision_tasks": precision_tasks,
        "document_tasks": document_tasks,
        "section_tasks": section_tasks,
    }


def select_next_batch(tasks: list[dict[str, Any]], *, batch_size: int) -> dict[str, Any]:
    eligible = [
        task
        for task in tasks
        if task["status_bucket"] != "done" and task["dependency_ready"]
    ]
    if not eligible:
        return {
            "selected": [],
            "reason": "no dependency-ready unfinished queue items",
            "eligible_count": 0,
        }

    first = eligible[0]
    group = first["batch_group"]
    selected = [
        task for task in eligible if task["batch_group"] == group
    ][:batch_size]
    reason = (
        f"selected batch_group={group}; "
        f"{len(selected)} eligible item(s) before next dependency or risk boundary"
    )
    if len(selected) == 1:
        reason += "; single-item batch allowed only because no same-group companion is eligible"
    elif len(selected) < 3:
        reason += "; fewer than 3 same-group items are currently eligible"
    return {"selected": selected, "reason": reason, "eligible_count": len(eligible)}


def md_cell(value: Any, *, limit: int = 120) -> str:
    if isinstance(value, list):
        text = "<br>".join(str(item) for item in value)
    else:
        text = str(value)
    text = text.replace("|", "\\|").replace("\n", "<br>")
    if len(text) > limit:
        return text[: limit - 3] + "..."
    return text


def render_table(tasks: list[dict[str, Any]], next_batch: dict[str, Any], source: str) -> str:
    generated = datetime.now(UTC).replace(microsecond=0).isoformat()
    lines = [
        "# Agent Task Queue",
        "",
        "This file is generated from the target design implementation queue. It is the agent-facing task table for batch-first development; update it by running `python tools/agent_task_queue.py build --write` after the design queue changes.",
        "",
        f"- Generated: `{generated}`",
        f"- Source: `{source}`",
        f"- Total tasks: `{len(tasks)}`",
        f"- Next batch reason: `{next_batch['reason']}`",
        "",
        "## Next Batch",
        "",
        "| Order | Group | Task | Capability | Owner | Status | Targets | Tests | Command |",
        "|---|---:|---|---|---|---|---|---|---|",
    ]
    for task in next_batch["selected"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(task["order"]),
                    md_cell(task["batch_group"]),
                    md_cell(task["task_id"]),
                    md_cell(task["capability_id"]),
                    md_cell(task["owner_package"]),
                    md_cell(task["status"]),
                    md_cell(task["target_files"]),
                    md_cell(task["tests"]),
                    md_cell(task["required_command"], limit=160),
                ]
            )
            + " |"
        )
    if not next_batch["selected"]:
        lines.append("| - | - | no dependency-ready unfinished item | - | - | - | - | - | - |")

    lines.extend(
        [
            "",
            "## Full Queue",
            "",
            "| Order | Group | Task | Capability | Owner | Status | Dependencies | Missing Dependencies | Targets | Tests | Stop Conditions |",
            "|---|---:|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for task in tasks:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(task["order"]),
                    md_cell(task["batch_group"]),
                    md_cell(task["task_id"]),
                    md_cell(task["capability_id"]),
                    md_cell(task["owner_package"]),
                    md_cell(task["status"]),
                    md_cell(task["dependency_ids"]),
                    md_cell(task["missing_dependencies"]),
                    md_cell(task["target_files"]),
                    md_cell(task["tests"]),
                    md_cell(task["stop_conditions"], limit=180),
                ]
            )
            + " |"
        )
    lines.append("")
    return "\n".join(lines)


def render_full_table(payload: dict[str, Any]) -> str:
    lines = [
        "# Agent Full Implementation Tasks",
        "",
        "This generated file decomposes the target design document tree into an agent-facing implementation backlog. It is generated from `DOC_INDEX.yaml`, the design-tree filesystem, and the precision implementation queue.",
        "",
        f"- Generated: `{payload['generated_at']}`",
        f"- Design root: `{payload['source_design_root']}`",
        f"- DOC_INDEX: `{payload['source_doc_index']}`",
        f"- Precision implementation tasks: `{payload['precision_task_count']}`",
        f"- Document tasks: `{payload['document_task_count']}`",
        f"- Section tasks: `{payload['section_task_count']}`",
        f"- Indexed documents: `{payload['coverage']['indexed_documents']}`",
        f"- Filesystem documents: `{payload['coverage']['filesystem_documents']}`",
        f"- Indexed present: `{payload['coverage']['indexed_present']}`",
        f"- Filesystem only: `{payload['coverage']['filesystem_only']}`",
        f"- Indexed missing: `{payload['coverage']['indexed_missing']}`",
        "",
        "## Precision Implementation Queue",
        "",
        "| Order | Group | Task | Capability | Owner | Status | Targets | Tests |",
        "|---|---:|---|---|---|---|---|---|",
    ]
    for task in payload["precision_tasks"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(task["order"]),
                    md_cell(task["batch_group"]),
                    md_cell(task["task_id"]),
                    md_cell(task["capability_id"]),
                    md_cell(task["owner_package"]),
                    md_cell(task["status"]),
                    md_cell(task["target_files"], limit=160),
                    md_cell(task["tests"], limit=140),
                ]
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## Document Implementation Backlog",
            "",
            "| Task | Source State | Layer | Source | Owner | Action | Priority | Related Precision Tasks | Sections | Acceptance |",
            "|---|---|---|---|---|---|---|---|---:|---|",
        ]
    )
    for task in payload["document_tasks"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(task["task_id"]),
                    md_cell(task["source_state"]),
                    md_cell(task["layer"]),
                    md_cell(task["source_path"], limit=180),
                    md_cell(task["owner"]),
                    md_cell(task["action"], limit=80),
                    md_cell(task["priority"]),
                    md_cell(task["related_precision_tasks"]),
                    md_cell(task["section_task_count"]),
                    md_cell(task["acceptance"], limit=180),
                ]
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## Section Implementation Backlog",
            "",
            "| Task | Parent | Source | Line | Level | Owner | Action | Section |",
            "|---|---|---|---:|---:|---|---|---|",
        ]
    )
    for task in payload["section_tasks"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(task["task_id"]),
                    md_cell(task["parent_task_id"]),
                    md_cell(task["source_path"], limit=160),
                    md_cell(task["line"]),
                    md_cell(task["level"]),
                    md_cell(task["owner"]),
                    md_cell(task["action"], limit=80),
                    md_cell(task["title"], limit=180),
                ]
            )
            + " |"
        )
    lines.append("")
    return "\n".join(lines)


def build_payload(design_root: Path, *, batch_size: int) -> dict[str, Any]:
    queue = load_design_queue(design_root)
    tasks = compile_tasks(queue)
    next_batch = select_next_batch(tasks, batch_size=batch_size)
    return {
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "source_path": queue["_source_path"],
        "task_count": len(tasks),
        "next_batch": next_batch,
        "tasks": tasks,
    }


def write_outputs(payload: dict[str, Any], full_payload: dict[str, Any] | None = None) -> None:
    with OUTPUT_JSON.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    with OUTPUT_MD.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_table(payload["tasks"], payload["next_batch"], payload["source_path"]))
    if full_payload is not None:
        with FULL_OUTPUT_JSON.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(full_payload, ensure_ascii=False, indent=2) + "\n")
        with FULL_OUTPUT_MD.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_full_table(full_payload))


def print_next_batch(payload: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload["next_batch"], ensure_ascii=False, indent=2))
        return
    print(f"source: {payload['source_path']}")
    print(f"task_count: {payload['task_count']}")
    print(f"next_batch_reason: {payload['next_batch']['reason']}")
    print("next_batch:")
    for task in payload["next_batch"]["selected"]:
        print(f"- {task['order']} {task['task_id']} {task['capability_id']}")
        print(f"  owner: {task['owner_package']}")
        print(f"  targets: {', '.join(task['target_files'])}")
        print(f"  tests: {', '.join(task['tests'])}")
        print(f"  command: {task['required_command']}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build and read the batch-first agent task queue from design specs."
    )
    parser.add_argument("command", choices=["build", "next", "full"])
    parser.add_argument("--design-root", type=Path, default=DEFAULT_DESIGN_ROOT)
    parser.add_argument("--batch-size", type=int, default=6)
    parser.add_argument("--write", action="store_true", help="write generated queue files")
    parser.add_argument("--json", action="store_true", help="print JSON for the next batch")
    args = parser.parse_args()

    payload = build_payload(args.design_root, batch_size=args.batch_size)
    full_payload = build_full_payload(args.design_root, payload["tasks"])
    if args.write or args.command == "build":
        write_outputs(payload, full_payload)
    if args.command == "next":
        print_next_batch(payload, as_json=args.json)
    elif args.command == "full":
        if args.write:
            write_outputs(payload, full_payload)
        if args.json:
            print(json.dumps(full_payload, ensure_ascii=False, indent=2))
        else:
            print(f"precision_tasks: {full_payload['precision_task_count']}")
            print(f"document_tasks: {full_payload['document_task_count']}")
            print(f"section_tasks: {full_payload['section_task_count']}")
            print(f"wrote {FULL_OUTPUT_MD if args.write else '(use --write to write markdown)'}")
    else:
        print(f"wrote {OUTPUT_MD}")
        print(f"wrote {OUTPUT_JSON}")
        print(f"wrote {FULL_OUTPUT_MD}")
        print(f"wrote {FULL_OUTPUT_JSON}")
        print(f"next_batch_reason: {payload['next_batch']['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
