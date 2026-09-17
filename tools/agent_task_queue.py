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
EXECUTION_BATCHES_MD = ROOT / "docs" / "execution" / "AGENT_EXECUTION_BATCHES.md"
EXECUTION_BATCHES_JSON = ROOT / "docs" / "execution" / "AGENT_EXECUTION_BATCHES.json"
EXECUTION_PLAN_MD = ROOT / "docs" / "execution" / "AGENT_EXECUTION_PLAN.md"
EXECUTION_PLAN_JSON = ROOT / "docs" / "execution" / "AGENT_EXECUTION_PLAN.json"
CLAIMED_BATCH_MD = ROOT / "docs" / "execution" / "AGENT_CLAIMED_BATCH.md"
CLAIMED_BATCH_JSON = ROOT / "docs" / "execution" / "AGENT_CLAIMED_BATCH.json"
PLAN_STATE_FIELDS = (
    "status",
    "claim_status",
    "claimed_by",
    "claimed_at",
    "completed_by",
    "completed_at",
)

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

OWNER_TARGET_HINTS = {
    "chem_compute_core": ["packages/chem_compute_core/src/chem_compute_core/"],
    "chem_compute_campaign": ["packages/chem_compute_campaign/src/chem_compute_campaign/"],
    "chem_compute_lit": ["packages/chem_compute_lit/src/chem_compute_lit/"],
    "chem_compute_knowledge": ["packages/chem_compute_knowledge/src/chem_compute_knowledge/"],
    "chem_compute_lit/chem_compute_knowledge": [
        "packages/chem_compute_lit/src/chem_compute_lit/",
        "packages/chem_compute_knowledge/src/chem_compute_knowledge/",
    ],
    "chem_compute_ops": ["packages/chem_compute_ops/src/chem_compute_ops/"],
    "chem_compute_cli": ["packages/chem_compute_cli/src/chem_compute_cli/"],
    "chem_compute_vasp": ["packages/chem_compute_vasp/src/chem_compute_vasp/"],
    "chem_compute_gaussian": ["packages/chem_compute_gaussian/src/chem_compute_gaussian/"],
    "chem_compute_md": ["packages/chem_compute_md/src/chem_compute_md/"],
    "chem_compute_ml": ["packages/chem_compute_ml/src/chem_compute_ml/"],
    "cross_package": ["docs/execution/", "packages/"],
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
    if doc.get("disable_related_precision"):
        return []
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


def unique_strings(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            result.append(value)
            seen.add(value)
    return result


def priority_rank(priority: str) -> int:
    match = re.match(r"P(\d+)", priority)
    if match:
        return int(match.group(1))
    return 9


def suggested_targets_for_docs(docs: list[dict[str, Any]], precision_tasks: list[dict[str, Any]]) -> list[str]:
    by_id = {task["task_id"]: task for task in precision_tasks}
    targets: list[str] = []
    for doc in docs:
        if not doc.get("disable_related_precision"):
            for task_id in doc.get("related_precision_tasks", []):
                targets.extend(by_id.get(task_id, {}).get("target_files", []))
        owner = str(doc.get("owner") or "")
        targets.extend(OWNER_TARGET_HINTS.get(owner, []))
    return unique_strings(targets)


def validation_for_docs(docs: list[dict[str, Any]], precision_tasks: list[dict[str, Any]]) -> list[str]:
    by_id = {task["task_id"]: task for task in precision_tasks}
    commands: list[str] = []
    for doc in docs:
        if doc.get("disable_related_precision"):
            continue
        for task_id in doc.get("related_precision_tasks", []):
            command = by_id.get(task_id, {}).get("required_command")
            if command:
                commands.append(str(command))
    if not commands:
        commands.append("python tools/agent_task_queue.py build --write")
        commands.append("python tools/verify_repo_contracts.py")
    return unique_strings(commands)


def chunked(items: list[dict[str, Any]], size: int) -> list[list[dict[str, Any]]]:
    return [items[index : index + size] for index in range(0, len(items), size)]


def build_execution_batches(full_payload: dict[str, Any], *, batch_size: int) -> dict[str, Any]:
    precision_tasks = list(full_payload["precision_tasks"])
    section_tasks = list(full_payload["section_tasks"])
    sections_by_parent: dict[str, list[dict[str, Any]]] = {}
    for section in section_tasks:
        sections_by_parent.setdefault(section["parent_task_id"], []).append(section)

    batches: list[dict[str, Any]] = []
    precision_groups: dict[int, list[dict[str, Any]]] = {}
    for task in precision_tasks:
        if task["status_bucket"] == "done":
            continue
        precision_groups.setdefault(int(task["batch_group"]), []).append(task)
    for group in sorted(precision_groups):
        tasks = precision_groups[group]
        ready = all(task["dependency_ready"] for task in tasks)
        batches.append(
            {
                "batch_id": f"EXEC-PRECISION-{group:03d}",
                "batch_kind": "precision_implementation",
                "status": "available" if ready else "blocked_by_dependency",
                "owner": ",".join(unique_strings([task["owner_package"] for task in tasks])),
                "priority": "P0",
                "layer": "08_实施规格",
                "action": "implement_precision_queue_items",
                "source_precision_tasks": [task["task_id"] for task in tasks],
                "source_document_tasks": [],
                "source_section_tasks": [],
                "source_paths": unique_strings([task["slice_card"] for task in tasks if task["slice_card"]]),
                "target_files": unique_strings([target for task in tasks for target in task["target_files"]]),
                "validation_commands": unique_strings(
                    [task["required_command"] for task in tasks if task["required_command"]]
                ),
                "acceptance": "all precision queue tests pass and generated task tables refresh cleanly",
                "stop_conditions": unique_strings(
                    [condition for task in tasks for condition in task["stop_conditions"]]
                ),
                "claim_status": "available" if ready else "blocked",
                "claim_command": f"python tools/agent_task_queue.py claim --batch-id EXEC-PRECISION-{group:03d} --write",
            }
        )

    doc_tasks = sorted(
        full_payload["document_tasks"],
        key=lambda item: (
            priority_rank(str(item.get("priority", "P9"))),
            str(item.get("layer", "")),
            str(item.get("owner", "")),
            str(item.get("action", "")),
            str(item.get("task_id", "")),
        ),
    )
    grouped_docs: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = {}
    for doc in doc_tasks:
        key = (
            str(doc.get("priority", "P2")),
            str(doc.get("layer", "")),
            str(doc.get("owner", "")),
            str(doc.get("action", "")),
            str(doc.get("source_state", "")),
        )
        grouped_docs.setdefault(key, []).append(doc)

    promoted_index = 1
    for key in sorted(
        grouped_docs,
        key=lambda item: (priority_rank(item[0]), item[1], item[2], item[3], item[4]),
    ):
        docs = grouped_docs[key]
        for group_docs in chunked(docs, batch_size):
            section_ids = [
                section["task_id"]
                for doc in group_docs
                for section in sections_by_parent.get(doc["task_id"], [])
            ]
            source_state = key[4]
            status = "available" if source_state != "indexed_missing" else "blocked_missing_source_doc"
            batches.append(
                {
                    "batch_id": f"EXEC-DESIGN-{promoted_index:04d}",
                    "batch_kind": "promoted_design_backlog",
                    "status": status,
                    "owner": key[2],
                    "priority": key[0],
                    "layer": key[1],
                    "action": key[3],
                    "source_precision_tasks": unique_strings(
                        [
                            task_id
                            for doc in group_docs
                            for task_id in doc.get("related_precision_tasks", [])
                        ]
                    ),
                    "source_document_tasks": [doc["task_id"] for doc in group_docs],
                    "source_section_tasks": section_ids,
                    "source_paths": [doc["source_path"] for doc in group_docs],
                    "target_files": suggested_targets_for_docs(group_docs, precision_tasks),
                    "validation_commands": validation_for_docs(group_docs, precision_tasks),
                    "acceptance": (
                        "source documents are implemented, verified, or promoted into "
                        "precision queue items with focused validation"
                    ),
                    "stop_conditions": unique_strings(
                        [condition for doc in group_docs for condition in doc["stop_conditions"]]
                    ),
                    "claim_status": "available" if status == "available" else "blocked",
                    "claim_command": f"python tools/agent_task_queue.py claim --batch-id EXEC-DESIGN-{promoted_index:04d} --write",
                }
            )
            promoted_index += 1

    available = [batch for batch in batches if batch["claim_status"] == "available"]
    return {
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "batch_count": len(batches),
        "available_batch_count": len(available),
        "blocked_batch_count": len(batches) - len(available),
        "source_document_task_count": full_payload["document_task_count"],
        "source_section_task_count": full_payload["section_task_count"],
        "source_precision_task_count": full_payload["precision_task_count"],
        "next_available_batch_id": available[0]["batch_id"] if available else "",
        "batches": batches,
    }


def select_claim_batch(execution_payload: dict[str, Any], batch_id: str | None) -> dict[str, Any]:
    batches = execution_payload["batches"]
    if batch_id:
        for batch in batches:
            if batch["batch_id"] == batch_id:
                return batch
        raise ValueError(f"batch not found: {batch_id}")
    for batch in batches:
        if batch["claim_status"] == "available":
            return batch
    raise ValueError("no available execution batch")


MANUAL_PLAN_BATCHES = [
    {
        "batch_id": "PLAN-B000",
        "title": "Design constraints and generated backlog preflight",
        "phase": "P0_preflight",
        "status": "reference_ready",
        "depends_on": [],
        "precision_ids": [],
        "path_prefixes": [
            "README_从这里开始",
            "00_总览/",
            "DOC_INDEX.yaml",
            "08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md",
            "08_实施规格/README_实施规格层说明.md",
            "ChemCompute_全程序落地超级执行清单.md",
        ],
        "disable_related_precision": True,
        "disable_suggested_targets": True,
        "target_files": ["docs/execution/", "tools/agent_task_queue.py"],
        "owner": "cross_package",
        "goal": "Keep global constraints, pitfalls, and generated task tables visible before implementation.",
    },
    {
        "batch_id": "PLAN-B001",
        "title": "Core state models and authorization foundation",
        "phase": "P1_core_foundation",
        "status": "available",
        "depends_on": [],
        "precision_ids": ["TASK-001-core-001", "TASK-002-core-002"],
        "doc_ids": [
            "DESIGN-DOC-0009",
            "DESIGN-DOC-0011",
            "DESIGN-DOC-0012",
            "DESIGN-DOC-0013",
            "DESIGN-DOC-0014",
            "DESIGN-DOC-0158",
            "DESIGN-DOC-0186",
            "DESIGN-DOC-0187",
            "DESIGN-DOC-0188",
            "DESIGN-DOC-0189",
            "DESIGN-DOC-0191",
            "DESIGN-DOC-0192",
            "DESIGN-DOC-0207",
        ],
        "owner": "chem_compute_core",
        "goal": "Implement authoritative state DTOs and approval/authorization ticket models first.",
    },
    {
        "batch_id": "PLAN-B002",
        "title": "Artifact provenance, mission service, source quality, and repair admission",
        "phase": "P2_core_services",
        "status": "blocked_by_PLAN-B001",
        "depends_on": ["PLAN-B001"],
        "precision_ids": ["TASK-003-core-003", "TASK-004-campaign-001", "TASK-005-lit-001", "TASK-006-ops-001"],
        "doc_ids": ["DESIGN-DOC-0190", "DESIGN-DOC-0193", "DESIGN-DOC-0196", "DESIGN-DOC-0199", "DESIGN-DOC-0209", "DESIGN-DOC-0212", "DESIGN-DOC-0215", "DESIGN-DOC-0218"],
        "owner": "chem_compute_core,chem_compute_campaign,chem_compute_lit,chem_compute_ops",
        "goal": "Close the first cross-package local evidence path after state and authorization exist.",
    },
    {
        "batch_id": "PLAN-B003",
        "title": "Knowledge evidence and claim basics",
        "phase": "P3_knowledge_seed",
        "status": "blocked_by_PLAN-B002",
        "depends_on": ["PLAN-B002"],
        "precision_ids": ["TASK-007-know-001"],
        "doc_ids": ["DESIGN-DOC-0112", "DESIGN-DOC-0195", "DESIGN-DOC-0211"],
        "owner": "chem_compute_knowledge",
        "goal": "Bind local evidence and draft claims without releasing scientific claims.",
    },
    {
        "batch_id": "PLAN-B004",
        "title": "Research decision chain and taskgraph gate",
        "phase": "P4_research_decision",
        "status": "blocked_by_PLAN-B002",
        "depends_on": ["PLAN-B002", "PLAN-B003"],
        "precision_ids": [
            "TASK-C2-001-research-question",
            "TASK-C2-002-research-context",
            "TASK-C2-003-candidate-workflows",
            "TASK-C2-004-workflow-scoring",
            "TASK-C2-005-method-modeling-parameter",
            "TASK-C2-006-decision-to-taskgraph",
        ],
        "doc_ids": [
            "DESIGN-DOC-0015",
            "DESIGN-DOC-0025",
            "DESIGN-DOC-0026",
            "DESIGN-DOC-0053",
            "DESIGN-DOC-0116",
        ],
        "owner": "chem_compute_campaign",
        "goal": "Create the required ResearchDecisionPackage path before domain final input or real execution.",
    },
    {
        "batch_id": "PLAN-B005",
        "title": "Execution, gates, state machine, and package contracts",
        "phase": "P5_execution_contracts",
        "status": "blocked_by_PLAN-B001",
        "depends_on": ["PLAN-B001", "PLAN-B002"],
        "doc_ids": [
            "DESIGN-DOC-0016",
            "DESIGN-DOC-0017",
            "DESIGN-DOC-0018",
            "DESIGN-DOC-0019",
            "DESIGN-DOC-0020",
            "DESIGN-DOC-0021",
            "DESIGN-DOC-0022",
            "DESIGN-DOC-0023",
            "DESIGN-DOC-0024",
            "DESIGN-DOC-0029",
            "DESIGN-DOC-0032",
            "DESIGN-DOC-0033",
            "DESIGN-DOC-0038",
            "DESIGN-DOC-0113",
            "DESIGN-DOC-0114",
            "DESIGN-DOC-0115",
            "DESIGN-DOC-0117",
            "DESIGN-DOC-0118",
            "DESIGN-DOC-0119",
            "DESIGN-DOC-0120",
            "DESIGN-DOC-0151",
            "DESIGN-DOC-0154",
            "DESIGN-DOC-0155",
            "DESIGN-DOC-0157",
            "DESIGN-DOC-0165",
            "DESIGN-DOC-0168",
            "DESIGN-DOC-0169",
            "DESIGN-DOC-0174",
        ],
        "owner": "chem_compute_core,chem_compute_ops,chem_compute_cli",
        "goal": "Implement shared lifecycle, gates, side-effect controls, package fields, projections, and execution data contracts before deeper domain work.",
    },
    {
        "batch_id": "PLAN-B006",
        "title": "Common literature, structure, conversion, and reference-state capabilities",
        "phase": "P6_common_capabilities",
        "status": "blocked_by_PLAN-B004",
        "depends_on": ["PLAN-B004", "PLAN-B005"],
        "layer_prefixes": ["04_共性子程序/"],
        "exclude_doc_ids": ["DESIGN-DOC-0053"],
        "owner": "chem_compute_lit,chem_compute_knowledge,chem_compute_core",
        "goal": "Implement common cross-engine capabilities that domain engines depend on.",
    },
    {
        "batch_id": "PLAN-B007",
        "title": "Domain preview intake for VASP, Gaussian, MD, and ML",
        "phase": "P7_domain_preview",
        "status": "blocked_by_PLAN-B004",
        "depends_on": ["PLAN-B004", "PLAN-B005", "PLAN-B006"],
        "precision_ids": ["TASK-011-ml-001", "TASK-008-vasp-001", "TASK-009-gaussian-001", "TASK-010-md-001", "TASK-012-vasp-002"],
        "doc_ids": ["DESIGN-DOC-0194", "DESIGN-DOC-0197", "DESIGN-DOC-0198", "DESIGN-DOC-0200", "DESIGN-DOC-0201", "DESIGN-DOC-0202", "DESIGN-DOC-0203", "DESIGN-DOC-0210", "DESIGN-DOC-0213", "DESIGN-DOC-0214", "DESIGN-DOC-0216", "DESIGN-DOC-0217", "DESIGN-DOC-0219", "DESIGN-DOC-0220"],
        "owner": "chem_compute_vasp,chem_compute_gaussian,chem_compute_md,chem_compute_ml",
        "goal": "Expose local preview/intake capability for each domain without real compute.",
    },
    {
        "batch_id": "PLAN-B014",
        "title": "Legacy and OSS decision map before deep domain extraction",
        "phase": "P8_reuse_governance",
        "status": "blocked_by_PLAN-B002",
        "depends_on": ["PLAN-B002"],
        "path_prefixes": ["06_治理与参考/", "08_实施规格/05_LEGACY", "08_实施规格/06_OSS"],
        "doc_ids": ["DESIGN-DOC-0152", "DESIGN-DOC-0153"],
        "exclude_doc_ids": ["DESIGN-DOC-0112"],
        "disable_related_precision": True,
        "disable_suggested_targets": True,
        "target_files": [
            "docs/execution/OSS_REUSE_LEDGER.md",
            "docs/execution/LEGACY_REUSE_LEDGER.md",
            "docs/execution/SOURCE_REGISTRY.md",
        ],
        "owner": "cross_package",
        "goal": "Lock reuse decisions before domain-specific extraction or dependency adoption.",
    },
    {
        "batch_id": "PLAN-B008",
        "title": "VASP full domain implementation sequence",
        "phase": "P9_vasp_domain",
        "status": "blocked_by_PLAN-B007",
        "depends_on": ["PLAN-B007", "PLAN-B014"],
        "path_prefixes": ["05_领域子程序/VASP子程序/", "07_附录/35_VASP"],
        "doc_ids": ["DESIGN-DOC-0222", "DESIGN-DOC-0223"],
        "owner": "chem_compute_vasp",
        "goal": "Implement VASP task families, input preparation, execution preview, parsing, recovery, fixtures, and legacy/OSS mapping.",
    },
    {
        "batch_id": "PLAN-B009",
        "title": "Gaussian full domain implementation sequence",
        "phase": "P10_gaussian_domain",
        "status": "blocked_by_PLAN-B007",
        "depends_on": ["PLAN-B007", "PLAN-B014"],
        "path_prefixes": ["05_领域子程序/Gaussian子程序/", "07_附录/36_Gaussian"],
        "owner": "chem_compute_gaussian",
        "goal": "Implement Gaussian route preview, input preparation, execution preview, parsing, thermochemistry, recovery, fixtures, and legacy/OSS mapping.",
    },
    {
        "batch_id": "PLAN-B010",
        "title": "MD full domain implementation sequence",
        "phase": "P11_md_domain",
        "status": "blocked_by_PLAN-B007",
        "depends_on": ["PLAN-B007", "PLAN-B014"],
        "path_prefixes": ["05_领域子程序/MD子程序/", "07_附录/37_MD"],
        "owner": "chem_compute_md",
        "goal": "Implement MD task families, backend selection, protocol compile, trajectory analysis, recovery, fixtures, and legacy/OSS mapping.",
    },
    {
        "batch_id": "PLAN-B011",
        "title": "ML full domain implementation sequence",
        "phase": "P12_ml_domain",
        "status": "blocked_by_PLAN-B007",
        "depends_on": ["PLAN-B007", "PLAN-B014"],
        "path_prefixes": ["05_领域子程序/ML子程序/", "07_附录/38_ML"],
        "owner": "chem_compute_ml",
        "goal": "Implement ML input objects, dataset freeze, feature/training/evaluation preview, active learning bridge, recovery, fixtures, and legacy/OSS mapping.",
    },
    {
        "batch_id": "PLAN-B012",
        "title": "Interfaces, reports, projections, CLI, Web/API, and result wording",
        "phase": "P13_interfaces_reports",
        "status": "blocked_by_PLAN-B005",
        "depends_on": ["PLAN-B005", "PLAN-B007"],
        "doc_ids": [
            "DESIGN-DOC-0030",
            "DESIGN-DOC-0031",
            "DESIGN-DOC-0034",
            "DESIGN-DOC-0035",
            "DESIGN-DOC-0039",
            "DESIGN-DOC-0040",
            "DESIGN-DOC-0042",
            "DESIGN-DOC-0156",
            "DESIGN-DOC-0159",
            "DESIGN-DOC-0181",
            "DESIGN-DOC-0183",
            "DESIGN-DOC-0184",
        ],
        "owner": "chem_compute_cli,cross_package",
        "goal": "Expose implemented capabilities through CLI/API/projection/report surfaces without bypassing authoritative refs.",
    },
    {
        "batch_id": "PLAN-B013",
        "title": "Storage, event replay, lifecycle, and long-running operations",
        "phase": "P14_operations_storage",
        "status": "blocked_by_PLAN-B005",
        "depends_on": ["PLAN-B005", "PLAN-B012"],
        "doc_ids": [
            "DESIGN-DOC-0010",
            "DESIGN-DOC-0027",
            "DESIGN-DOC-0028",
            "DESIGN-DOC-0036",
            "DESIGN-DOC-0037",
            "DESIGN-DOC-0041",
            "DESIGN-DOC-0160",
        ],
        "owner": "chem_compute_core,chem_compute_ops",
        "goal": "Add durable storage/event/lifecycle behavior only after local contracts and interfaces are stable.",
    },
    {
        "batch_id": "PLAN-B015",
        "title": "Fixtures, examples, payload libraries, and acceptance packs",
        "phase": "P15_fixtures_examples",
        "status": "blocked_by_domain_batches",
        "depends_on": ["PLAN-B008", "PLAN-B009", "PLAN-B010", "PLAN-B011", "PLAN-B012"],
        "path_prefixes": ["07_附录/19_", "07_附录/20_", "07_附录/21_", "07_附录/22_", "07_附录/24_", "07_附录/25_", "07_附录/28_", "07_附录/29_", "07_附录/30_", "07_附录/31_", "07_附录/33_", "07_附录/34_", "07_附录/40_"],
        "doc_ids": ["DESIGN-DOC-0204"],
        "owner": "cross_package",
        "goal": "Materialize example payloads and fixture packs after their owner contracts exist.",
    },
    {
        "batch_id": "PLAN-B016",
        "title": "Audit artifacts, raw inventories, indexed-missing reconciliation, and maintenance",
        "phase": "P16_maintenance_reconciliation",
        "status": "blocked_until_mainline_stable",
        "depends_on": ["PLAN-B001", "PLAN-B014"],
        "path_prefixes": ["07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/", "08_实施规格/VERSION_DRIFT", "08_实施规格/00_SPEC_INDEX", "08_实施规格/IMPLEMENTATION_QUEUE", "08_实施规格/09_ENHANCEMENT"],
        "owner": "cross_package",
        "goal": "Reconcile raw audits and stale index entries after implementation paths are stable.",
    },
]


def docs_by_id(full_payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {task["task_id"]: task for task in full_payload["document_tasks"]}


def sections_by_parent(full_payload: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for section in full_payload["section_tasks"]:
        result.setdefault(section["parent_task_id"], []).append(section)
    return result


def precision_by_id(full_payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {task["task_id"]: task for task in full_payload["precision_tasks"]}


def document_matches_selector(doc: dict[str, Any], selector: dict[str, Any]) -> bool:
    source_path = str(doc.get("source_path", ""))
    if doc["task_id"] in selector.get("exclude_doc_ids", []):
        return False
    for prefix in selector.get("exclude_path_prefixes", []):
        if source_path.startswith(prefix):
            return False
    if doc["task_id"] in selector.get("doc_ids", []):
        return True
    for prefix in selector.get("path_prefixes", []):
        if source_path.startswith(prefix):
            return True
    for prefix in selector.get("layer_prefixes", []):
        if source_path.startswith(prefix):
            return True
    return False


def enrich_plan_batch(
    selector: dict[str, Any],
    full_payload: dict[str, Any],
) -> dict[str, Any]:
    doc_lookup = docs_by_id(full_payload)
    section_lookup = sections_by_parent(full_payload)
    precision_lookup = precision_by_id(full_payload)

    docs = [
        doc for doc in full_payload["document_tasks"] if document_matches_selector(doc, selector)
    ]
    explicit_doc_ids = selector.get("doc_ids", [])
    for doc_id in explicit_doc_ids:
        if doc_id in doc_lookup and doc_lookup[doc_id] not in docs:
            docs.append(doc_lookup[doc_id])
    docs = sorted(docs, key=lambda doc: doc["task_id"])

    precision_tasks = [
        precision_lookup[task_id]
        for task_id in selector.get("precision_ids", [])
        if task_id in precision_lookup
    ]
    if selector.get("disable_related_precision"):
        docs = [dict(doc, disable_related_precision=True) for doc in docs]

    related_precision_ids = unique_strings(
        [
            task_id
            for doc in docs
            if not doc.get("disable_related_precision")
            for task_id in doc.get("related_precision_tasks", [])
        ]
    )
    for task_id in related_precision_ids:
        if task_id in precision_lookup and precision_lookup[task_id] not in precision_tasks:
            precision_tasks.append(precision_lookup[task_id])

    evidence_refs: list[dict[str, Any]] = []
    section_ids: list[str] = []
    for doc in docs:
        sections = section_lookup.get(doc["task_id"], [])
        selected_sections = sections[:8]
        section_ids.extend(section["task_id"] for section in sections)
        evidence_refs.append(
            {
                "document_task_id": doc["task_id"],
                "source_path": doc["source_path"],
                "source_state": doc["source_state"],
                "title": doc["title"],
                "section_task_count": len(sections),
                "read_sections_first": [
                    {
                        "section_task_id": section["task_id"],
                        "line": section["line"],
                        "level": section["level"],
                        "title": section["title"],
                    }
                    for section in selected_sections
                ],
            }
        )

    target_files = unique_strings(
        selector.get("target_files", [])
        + [
            target
            for task in precision_tasks
            for target in task.get("target_files", [])
        ]
        + (
            []
            if selector.get("disable_suggested_targets")
            else suggested_targets_for_docs(docs, full_payload["precision_tasks"])
        )
    )
    validation_commands = unique_strings(
        [
            command
            for task in precision_tasks
            for command in [task.get("required_command", "")]
            if command
        ]
        + validation_for_docs(docs, full_payload["precision_tasks"])
    )
    stop_conditions = unique_strings(
        [condition for task in precision_tasks for condition in task.get("stop_conditions", [])]
        + [condition for doc in docs for condition in doc.get("stop_conditions", [])]
    )

    return {
        "batch_id": selector["batch_id"],
        "title": selector["title"],
        "phase": selector["phase"],
        "status": selector["status"],
        "claim_status": "available" if selector["status"] == "available" else "blocked",
        "claimed_by": "",
        "claimed_at": "",
        "completed_by": "",
        "completed_at": "",
        "depends_on": selector.get("depends_on", []),
        "parallel_with": selector.get("parallel_with", []),
        "owner": selector["owner"],
        "goal": selector["goal"],
        "source_precision_tasks": [task["task_id"] for task in precision_tasks],
        "source_document_tasks": [doc["task_id"] for doc in docs],
        "source_section_tasks": section_ids,
        "source_paths": [doc["source_path"] for doc in docs],
        "evidence_refs": evidence_refs,
        "target_files": target_files,
        "validation_commands": validation_commands,
        "acceptance": "finish batch goal, update exact batch status, and pass listed validation commands",
        "stop_conditions": stop_conditions,
        "claim_command": f"python tools/agent_task_queue.py claim --batch-id {selector['batch_id']} --write",
        "complete_command": f"python tools/agent_task_queue.py complete --batch-id {selector['batch_id']} --write",
    }


def build_manual_plan(full_payload: dict[str, Any]) -> dict[str, Any]:
    batches = [enrich_plan_batch(selector, full_payload) for selector in MANUAL_PLAN_BATCHES]
    plan = {
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "plan_kind": "manual_dependency_ordered_execution_plan",
        "design_document_task_count": full_payload["document_task_count"],
        "design_section_task_count": full_payload["section_task_count"],
        "precision_task_count": full_payload["precision_task_count"],
        "batch_count": len(batches),
        "batches": batches,
    }
    apply_existing_plan_state(plan)
    refresh_plan_status(plan)
    plan["coverage"] = compute_plan_coverage(plan, full_payload)
    validate_plan_coverage(plan)
    return plan


def load_existing_plan_state() -> dict[str, dict[str, str]]:
    if not EXECUTION_PLAN_JSON.exists():
        return {}
    try:
        existing = json.loads(EXECUTION_PLAN_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    state: dict[str, dict[str, str]] = {}
    for batch in existing.get("batches", []):
        batch_id = batch.get("batch_id")
        if not batch_id:
            continue
        state[batch_id] = {
            field: str(batch.get(field, ""))
            for field in PLAN_STATE_FIELDS
            if batch.get(field, "") not in ("", None)
        }
    return state


def apply_existing_plan_state(plan: dict[str, Any]) -> None:
    existing_state = load_existing_plan_state()
    if not existing_state:
        return
    for batch in plan["batches"]:
        state = existing_state.get(batch["batch_id"], {})
        for field in PLAN_STATE_FIELDS:
            if field in state:
                batch[field] = state[field]


def refresh_plan_status(plan: dict[str, Any]) -> None:
    completed = {
        batch["batch_id"]
        for batch in plan["batches"]
        if batch.get("claim_status") == "completed" or batch.get("status") == "completed"
    }
    for batch in plan["batches"]:
        if batch.get("claim_status") in {"claimed", "completed"}:
            continue
        if batch.get("status") == "reference_ready":
            batch["claim_status"] = "reference"
            continue
        dependencies = batch.get("depends_on", [])
        if dependencies and all(dependency in completed for dependency in dependencies):
            batch["status"] = "available"
            batch["claim_status"] = "available"
        elif not dependencies and batch.get("status") == "available":
            batch["claim_status"] = "available"
        else:
            batch["claim_status"] = "blocked"
    plan["available_batch_ids"] = [
        batch["batch_id"] for batch in plan["batches"] if batch["claim_status"] == "available"
    ]
    plan["blocked_batch_ids"] = [
        batch["batch_id"] for batch in plan["batches"] if batch["claim_status"] == "blocked"
    ]
    plan["reference_batch_ids"] = [
        batch["batch_id"] for batch in plan["batches"] if batch["claim_status"] == "reference"
    ]
    plan["claimed_batch_ids"] = [
        batch["batch_id"] for batch in plan["batches"] if batch["claim_status"] == "claimed"
    ]
    plan["completed_batch_ids"] = [
        batch["batch_id"] for batch in plan["batches"] if batch["claim_status"] == "completed"
    ]


def count_assignments(batches: list[dict[str, Any]], field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for batch in batches:
        for task_id in batch.get(field, []):
            counts[task_id] = counts.get(task_id, 0) + 1
    return counts


def compute_plan_coverage(plan: dict[str, Any], full_payload: dict[str, Any]) -> dict[str, Any]:
    document_counts = count_assignments(plan["batches"], "source_document_tasks")
    section_counts = count_assignments(plan["batches"], "source_section_tasks")
    expected_doc_ids = {task["task_id"] for task in full_payload["document_tasks"]}
    expected_section_ids = {task["task_id"] for task in full_payload["section_tasks"]}
    assigned_doc_ids = set(document_counts)
    assigned_section_ids = set(section_counts)
    missing_docs = sorted(expected_doc_ids - assigned_doc_ids)
    missing_sections = sorted(expected_section_ids - assigned_section_ids)
    duplicate_docs = sorted(task_id for task_id, count in document_counts.items() if count > 1)
    duplicate_sections = sorted(task_id for task_id, count in section_counts.items() if count > 1)
    return {
        "assigned_document_task_count": len(assigned_doc_ids),
        "assigned_section_task_count": len(assigned_section_ids),
        "missing_document_task_count": len(missing_docs),
        "missing_section_task_count": len(missing_sections),
        "duplicate_document_task_count": len(duplicate_docs),
        "duplicate_section_task_count": len(duplicate_sections),
        "missing_document_tasks": missing_docs,
        "missing_section_tasks": missing_sections,
        "duplicate_document_tasks": duplicate_docs,
        "duplicate_section_tasks": duplicate_sections,
    }


def validate_plan_coverage(plan: dict[str, Any]) -> None:
    coverage = plan["coverage"]
    problems = []
    if coverage["missing_document_task_count"]:
        problems.append(f"missing document tasks: {coverage['missing_document_tasks'][:10]}")
    if coverage["missing_section_task_count"]:
        problems.append(f"missing section tasks: {coverage['missing_section_tasks'][:10]}")
    if coverage["duplicate_document_task_count"]:
        problems.append(f"duplicate document tasks: {coverage['duplicate_document_tasks'][:10]}")
    if coverage["duplicate_section_task_count"]:
        problems.append(f"duplicate section tasks: {coverage['duplicate_section_tasks'][:10]}")
    if problems:
        raise ValueError("manual execution plan coverage is incomplete: " + "; ".join(problems))


def render_execution_plan(plan: dict[str, Any]) -> str:
    lines = [
        "# Agent Execution Plan",
        "",
        "This is the manually ordered execution plan for agents. Use it to claim batches, read source design sections by exact path and line, work in parallel only where dependencies allow, and mark completion after validation.",
        "",
        f"- Generated: `{plan['generated_at']}`",
        f"- Precision tasks: `{plan['precision_task_count']}`",
        f"- Design document tasks: `{plan['design_document_task_count']}`",
        f"- Design section tasks: `{plan['design_section_task_count']}`",
        f"- Batches: `{plan['batch_count']}`",
        f"- Available now: `{', '.join(plan['available_batch_ids'])}`",
        f"- Reference batches: `{', '.join(plan.get('reference_batch_ids', []))}`",
        f"- Claimed batches: `{', '.join(plan.get('claimed_batch_ids', [])) or 'none'}`",
        f"- Completed batches: `{', '.join(plan.get('completed_batch_ids', [])) or 'none'}`",
        f"- Assigned design documents: `{plan['coverage']['assigned_document_task_count']} / {plan['design_document_task_count']}`",
        f"- Assigned design sections: `{plan['coverage']['assigned_section_task_count']} / {plan['design_section_task_count']}`",
        f"- Missing documents: `{plan['coverage']['missing_document_task_count']}`",
        f"- Missing sections: `{plan['coverage']['missing_section_task_count']}`",
        f"- Duplicate documents: `{plan['coverage']['duplicate_document_task_count']}`",
        f"- Duplicate sections: `{plan['coverage']['duplicate_section_task_count']}`",
        "",
        "## Ordered Batches",
        "",
        "| Batch | Phase | Status | Depends On | Owner | Goal | Source Docs | Source Sections | Targets | Validation |",
        "|---|---|---|---|---|---|---:|---:|---|---|",
    ]
    for batch in plan["batches"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(batch["batch_id"]),
                    md_cell(batch["phase"]),
                    md_cell(batch["status"]),
                    md_cell(batch["depends_on"]),
                    md_cell(batch["owner"], limit=140),
                    md_cell(batch["goal"], limit=220),
                    md_cell(len(batch["source_document_tasks"])),
                    md_cell(len(batch["source_section_tasks"])),
                    md_cell(batch["target_files"], limit=180),
                    md_cell(batch["validation_commands"], limit=220),
                ]
            )
            + " |"
        )

    lines.extend(["", "## Batch Details", ""])
    for batch in plan["batches"]:
        lines.extend(
            [
                f"### {batch['batch_id']} - {batch['title']}",
                "",
                f"- Status: `{batch['status']}`",
                f"- Claim status: `{batch['claim_status']}`",
                f"- Depends on: `{', '.join(batch['depends_on']) if batch['depends_on'] else 'none'}`",
                f"- Owner: `{batch['owner']}`",
                f"- Goal: {batch['goal']}",
                f"- Claim: `{batch['claim_command']}`",
                f"- Complete: `{batch['complete_command']}`",
                f"- Precision tasks: `{', '.join(batch['source_precision_tasks']) if batch['source_precision_tasks'] else 'none'}`",
                "",
                "Source reading anchors:",
            ]
        )
        if not batch["evidence_refs"]:
            lines.append("- none")
        for ref in batch["evidence_refs"][:20]:
            lines.append(
                f"- `{ref['source_path']}` ({ref['document_task_id']}, {ref['source_state']}): {ref['title']}"
            )
            for section in ref["read_sections_first"]:
                lines.append(
                    f"  - line {section['line']}: {section['title']} ({section['section_task_id']})"
                )
            if ref["section_task_count"] > len(ref["read_sections_first"]):
                lines.append(
                    f"  - plus {ref['section_task_count'] - len(ref['read_sections_first'])} additional section task(s) in JSON"
                )
        if len(batch["evidence_refs"]) > 20:
            lines.append(f"- plus {len(batch['evidence_refs']) - 20} additional source document(s) in JSON")
        lines.extend(
            [
                "",
                "Validation commands:",
            ]
        )
        for command in batch["validation_commands"]:
            lines.append(f"- `{command}`")
        lines.extend(["", "Stop conditions:"])
        for condition in batch["stop_conditions"][:12]:
            lines.append(f"- `{condition}`")
        if len(batch["stop_conditions"]) > 12:
            lines.append(f"- plus {len(batch['stop_conditions']) - 12} additional stop condition(s) in JSON")
        lines.append("")
    return "\n".join(lines)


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


def render_execution_batches(payload: dict[str, Any]) -> str:
    lines = [
        "# Agent Execution Batches",
        "",
        "This generated file groups the full design backlog into coarse executable batches. The manually ordered plan in `AGENT_EXECUTION_PLAN.md` is authoritative for execution order.",
        "",
        f"- Generated: `{payload['generated_at']}`",
        f"- Batches: `{payload['batch_count']}`",
        f"- Available: `{payload['available_batch_count']}`",
        f"- Blocked: `{payload['blocked_batch_count']}`",
        f"- Next available: `{payload['next_available_batch_id']}`",
        "",
        "| Batch | Kind | Status | Owner | Priority | Layer | Action | Docs | Sections | Targets |",
        "|---|---|---|---|---|---|---|---:|---:|---|",
    ]
    for batch in payload["batches"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(batch["batch_id"]),
                    md_cell(batch["batch_kind"]),
                    md_cell(batch["status"]),
                    md_cell(batch["owner"], limit=120),
                    md_cell(batch["priority"]),
                    md_cell(batch["layer"], limit=120),
                    md_cell(batch["action"], limit=90),
                    md_cell(len(batch["source_document_tasks"])),
                    md_cell(len(batch["source_section_tasks"])),
                    md_cell(batch["target_files"], limit=180),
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


def write_outputs(
    payload: dict[str, Any],
    full_payload: dict[str, Any] | None = None,
    execution_payload: dict[str, Any] | None = None,
    plan_payload: dict[str, Any] | None = None,
) -> None:
    with OUTPUT_JSON.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    with OUTPUT_MD.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_table(payload["tasks"], payload["next_batch"], payload["source_path"]))
    if full_payload is not None:
        with FULL_OUTPUT_JSON.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(full_payload, ensure_ascii=False, indent=2) + "\n")
        with FULL_OUTPUT_MD.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_full_table(full_payload))
    if execution_payload is not None:
        with EXECUTION_BATCHES_JSON.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(execution_payload, ensure_ascii=False, indent=2) + "\n")
        with EXECUTION_BATCHES_MD.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_execution_batches(execution_payload))
    if plan_payload is not None:
        with EXECUTION_PLAN_JSON.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(plan_payload, ensure_ascii=False, indent=2) + "\n")
        with EXECUTION_PLAN_MD.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_execution_plan(plan_payload))


def mark_batch_state(batch: dict[str, Any], *, completed: bool, timestamp: str) -> dict[str, Any]:
    marked = dict(batch)
    if completed:
        marked["status"] = "completed"
        marked["claim_status"] = "completed"
        marked["completed_at"] = timestamp
    else:
        marked["status"] = "claimed"
        marked["claim_status"] = "claimed"
        marked["claimed_at"] = timestamp
    return marked


def update_plan_batch_state(plan: dict[str, Any], batch_id: str, *, completed: bool) -> dict[str, Any]:
    now = datetime.now(UTC).replace(microsecond=0).isoformat()
    for index, batch in enumerate(plan["batches"]):
        if batch["batch_id"] != batch_id:
            continue
        marked = mark_batch_state(batch, completed=completed, timestamp=now)
        plan["batches"][index] = marked
        refresh_plan_status(plan)
        return marked
    raise ValueError(f"batch not found: {batch_id}")


def write_claimed_batch(batch: dict[str, Any]) -> None:
    with CLAIMED_BATCH_JSON.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(batch, ensure_ascii=False, indent=2) + "\n")
    lines = [
        f"# Claimed Batch {batch['batch_id']}",
        "",
        f"- Status: `{batch['status']}`",
        f"- Owner: `{batch['owner']}`",
        f"- Goal: {batch['goal']}",
        f"- Depends on: `{', '.join(batch['depends_on']) if batch['depends_on'] else 'none'}`",
        "",
        "## Source Anchors",
        "",
    ]
    for ref in batch.get("evidence_refs", [])[:20]:
        lines.append(f"- `{ref['source_path']}` ({ref['document_task_id']}): {ref['title']}")
        for section in ref.get("read_sections_first", []):
            lines.append(f"  - line {section['line']}: {section['title']}")
    lines.extend(["", "## Validation", ""])
    for command in batch.get("validation_commands", []):
        lines.append(f"- `{command}`")
    with CLAIMED_BATCH_MD.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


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
    parser.add_argument("command", choices=["build", "next", "full", "batches", "plan", "claim", "complete"])
    parser.add_argument("--design-root", type=Path, default=DEFAULT_DESIGN_ROOT)
    parser.add_argument("--batch-size", type=int, default=6)
    parser.add_argument("--write", action="store_true", help="write generated queue files")
    parser.add_argument("--json", action="store_true", help="print JSON for the next batch")
    parser.add_argument("--batch-id", help="Execution plan batch ID to claim or complete.")
    args = parser.parse_args()

    payload = build_payload(args.design_root, batch_size=args.batch_size)
    full_payload = build_full_payload(args.design_root, payload["tasks"])
    execution_payload = build_execution_batches(full_payload, batch_size=args.batch_size)
    plan_payload = build_manual_plan(full_payload)
    if args.write or args.command == "build":
        write_outputs(payload, full_payload, execution_payload, plan_payload)
    if args.command == "next":
        print_next_batch(payload, as_json=args.json)
    elif args.command == "full":
        if args.write:
            write_outputs(payload, full_payload, execution_payload, plan_payload)
        if args.json:
            print(json.dumps(full_payload, ensure_ascii=False, indent=2))
        else:
            print(f"precision_tasks: {full_payload['precision_task_count']}")
            print(f"document_tasks: {full_payload['document_task_count']}")
            print(f"section_tasks: {full_payload['section_task_count']}")
            print(f"wrote {FULL_OUTPUT_MD if args.write else '(use --write to write markdown)'}")
    elif args.command == "batches":
        if args.write:
            write_outputs(payload, full_payload, execution_payload, plan_payload)
        if args.json:
            print(json.dumps(execution_payload, ensure_ascii=False, indent=2))
        else:
            print(f"batches: {execution_payload['batch_count']}")
            print(f"available: {execution_payload['available_batch_count']}")
            print(f"next_available: {execution_payload['next_available_batch_id']}")
            print(f"wrote {EXECUTION_BATCHES_MD if args.write else '(use --write to write markdown)'}")
    elif args.command == "plan":
        if args.write:
            write_outputs(payload, full_payload, execution_payload, plan_payload)
        if args.json:
            print(json.dumps(plan_payload, ensure_ascii=False, indent=2))
        else:
            print(f"plan_batches: {plan_payload['batch_count']}")
            print(f"available: {', '.join(plan_payload['available_batch_ids'])}")
            print(f"wrote {EXECUTION_PLAN_MD if args.write else '(use --write to write markdown)'}")
    elif args.command in {"claim", "complete"}:
        batch = select_claim_batch(plan_payload, args.batch_id)
        if args.command == "claim" and batch["claim_status"] != "available":
            raise ValueError(
                f"batch is not available to claim: {batch['batch_id']} ({batch['claim_status']})"
            )
        if args.command == "complete" and batch["claim_status"] not in {"claimed", "available"}:
            raise ValueError(
                f"batch is not ready to complete: {batch['batch_id']} ({batch['claim_status']})"
            )
        batch = update_plan_batch_state(
            plan_payload,
            batch["batch_id"],
            completed=args.command == "complete",
        )
        write_outputs(payload, full_payload, execution_payload, plan_payload)
        write_claimed_batch(batch)
        print(f"{args.command}ed {batch['batch_id']}")
        print(f"updated {EXECUTION_PLAN_MD}")
        print(f"updated {EXECUTION_PLAN_JSON}")
        print(f"wrote {CLAIMED_BATCH_MD}")
        print(f"wrote {CLAIMED_BATCH_JSON}")
    else:
        print(f"wrote {OUTPUT_MD}")
        print(f"wrote {OUTPUT_JSON}")
        print(f"wrote {FULL_OUTPUT_MD}")
        print(f"wrote {FULL_OUTPUT_JSON}")
        print(f"wrote {EXECUTION_BATCHES_MD}")
        print(f"wrote {EXECUTION_BATCHES_JSON}")
        print(f"wrote {EXECUTION_PLAN_MD}")
        print(f"wrote {EXECUTION_PLAN_JSON}")
        print(f"next_batch_reason: {payload['next_batch']['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
