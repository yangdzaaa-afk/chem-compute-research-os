#!/usr/bin/env python3
"""Audit the packaged VASP skill as a capability matrix, not as isolated examples."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.intent import route_intent
from vasp_brain.planner import ALIASES, build_workflow_plan
from vasp_brain.retrieve import KnowledgeIndex
from vasp_brain.rules import validate_workflows

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def audit(root: Path) -> dict[str, object]:
    matrix_path = root / "references/capability-matrix.json"
    data = json.loads(matrix_path.read_text(encoding="utf-8"))
    capabilities = data.get("capabilities", [])
    workflow_data = json.loads((root / "references/workflows/catalog.json").read_text(encoding="utf-8"))
    workflow_records = workflow_data.get("workflows", [])
    workflow_ids = {record.get("workflow_id") for record in workflow_records}
    catalog_contract_errors = validate_workflows(workflow_records)
    capability_workflow_ids = {
        str(item.get("workflow_id", "")) for item in capabilities
        if item.get("route_kind", "scientific_workflow") != "knowledge_answer"
    }
    missing_route_coverage = sorted(workflow_ids - capability_workflow_ids)
    unknown_capability_workflows = sorted(capability_workflow_ids - workflow_ids)
    anchored_workflow_ids = {
        str(item.get("workflow_id", "")) for item in capabilities
        if item.get("route_kind", "scientific_workflow") != "knowledge_answer"
        and str(item.get("task", "")).strip()
        and item.get("references") and item.get("must_find")
    }
    missing_anchor_coverage = sorted(workflow_ids - anchored_workflow_ids)
    composition_registry = json.loads((root / "references/workflows/composition-review-registry.json").read_text(encoding="utf-8"))
    registry_by_workflows = {
        tuple(sorted(entry.get("workflow_ids", []))): entry
        for entry in composition_registry.get("entries", [])
    }
    db = root / "index/vasp_knowledge.sqlite3"
    failures: list[dict[str, object]] = []
    checked = 0
    composition_checked = 0
    composition_gates_checked = 0
    if catalog_contract_errors:
        failures.append({"audit": "workflow_catalog_contracts", "problems": catalog_contract_errors})
    if missing_route_coverage or unknown_capability_workflows:
        failures.append({
            "audit": "workflow_route_coverage",
            "problems": [
                *["workflow has no registered capability route: " + item for item in missing_route_coverage],
                *["capability refers to unknown workflow: " + item for item in unknown_capability_workflows],
            ],
        })
    if missing_anchor_coverage:
        failures.append({
            "audit": "workflow_evidence_anchor_coverage",
            "problems": ["workflow has no regression route with both declared references and retrieval anchors: " + item for item in missing_anchor_coverage],
        })
    with KnowledgeIndex(db, readonly=True) as index:
        for capability in capabilities:
            checked += 1
            cid = str(capability.get("capability_id", ""))
            expected_intent = str(capability.get("intent_id", ""))
            workflow_id = str(capability.get("workflow_id", ""))
            route_kind = str(capability.get("route_kind", "scientific_workflow"))
            task = str(capability.get("task", ""))
            route = route_intent(task)
            problems: list[str] = []
            if route.intent_id != expected_intent:
                problems.append(f"route={route.intent_id}, expected={expected_intent}")
            if route_kind == "knowledge_answer":
                expected_route_workflow = str(capability.get("expected_route_workflow", "knowledge"))
                if route.workflow != expected_route_workflow:
                    problems.append(f"route workflow={route.workflow}, expected knowledge route={expected_route_workflow}")
            elif workflow_id not in workflow_ids:
                problems.append(f"missing workflow catalog entry: {workflow_id}")
            for reference in capability.get("references", []):
                if not (root / reference).exists():
                    problems.append(f"missing reference: {reference}")
            rows = index.query_routes(route, limit=50)
            routed_workflows = {ALIASES.get(value, value) for value in {route.workflow, *route.related_workflows, *(bundle.get("workflow", "") for bundle in route.evidence_bundles)}}
            if route_kind != "knowledge_answer" and ALIASES.get(route.workflow, route.workflow) != workflow_id and workflow_id not in routed_workflows:
                problems.append(f"workflow not routed: expected {workflow_id}, got {sorted(routed_workflows)}")
            # Packaged references are prerequisite reading material; they do not all
            # need to rank in the top-N retrieval pool. Pin evidence sources only
            # when the capability requires a specific source to be retrievable.
            for required_source in capability.get("required_evidence_sources", []):
                matched = [row for row in rows if all(row.get(key) == value for key, value in required_source.items())]
                if not matched:
                    problems.append(f"required evidence source not retrieved: {required_source}")
            # Load one selected source at a time for anchor checks; no internal catalog can satisfy them.
            haystack = "\n".join(
                f"{row['title']} {row['url']} " + index.connection.execute("SELECT body FROM documents WHERE doc_id=?", (row["doc_id"],)).fetchone()[0] for row in rows
            ).casefold()
            for term in capability.get("must_find", []):
                if str(term).casefold() not in haystack:
                    problems.append(f"retrieval miss: {term}")
            if route_kind != "knowledge_answer":
                plan = build_workflow_plan(route)
                plan_nodes = {node["id"] for node in plan.get("nodes", [])}
                plan_workflows = {node.get("workflow") for node in plan.get("nodes", [])}
                active_workflows = sorted(set(plan.get("terminal_steps", {})))
                if len(active_workflows) > 1:
                    composition_gates_checked += 1
                    if "decision:workflow_composition_review" not in plan_nodes:
                        problems.append("multi-workflow plan lacks an explicit composition review gate")
                    if not any("workflow composition requires model review" in item for item in plan.get("blocking_unknowns", [])):
                        problems.append("multi-workflow plan can appear complete without a composition review blocker")
                assertions = capability.get("plan_assertions", {})
                _check_plan_assertions(problems, assertions, plan, plan_nodes, plan_workflows, f"{cid}: ")
            if problems:
                failures.append({"capability_id": cid, "task": task, "problems": problems, "route_query": route.query, "results": [row["title"] for row in rows]})
        for case in data.get("composition_cases", []):
            composition_checked += 1
            cid = str(case.get("case_id", "<unknown>"))
            task = str(case.get("task", ""))
            route = route_intent(task, vasp_version=str(case.get("vasp_version", "unknown")))
            problems: list[str] = []
            actual_bundles = {item.get("workflow") for item in route.evidence_bundles}
            for expected in case.get("required_route_workflows", []):
                if expected not in actual_bundles:
                    problems.append(f"route missing evidence bundle: {expected}")
            plan = build_workflow_plan(route, choices=case.get("choices", {}), vasp_version=str(case.get("vasp_version", "unknown")))
            plan_nodes = {node["id"] for node in plan.get("nodes", [])}
            plan_workflows = {node.get("workflow") for node in plan.get("nodes", [])}
            active_workflows = tuple(sorted(set(plan.get("terminal_steps", {}))))
            registered = registry_by_workflows.get(active_workflows)
            if len(active_workflows) > 1:
                composition_gates_checked += 1
                gate = next((node for node in plan.get("nodes", []) if node.get("id") == "decision:workflow_composition_review"), None)
                if gate is None or gate.get("status") != "unresolved":
                    problems.append("multi-workflow case must retain an unresolved model-review gate")
                if not any("workflow composition requires model review" in item for item in plan.get("blocking_unknowns", [])):
                    problems.append("multi-workflow case must report a composition review blocker")
                if registered and registered.get("case_id") != cid:
                    problems.append(f"workflow signature is registered under unexpected case: {registered.get('case_id')}")
                if plan.get("composition_review", {}).get("status") == "regression_case_only" and not registered:
                    problems.append("plan claims a regression case that is absent from the composition registry")
            _check_plan_assertions(problems, case, plan, plan_nodes, plan_workflows, "")
            for edge in case.get("required_edges", []):
                if len(edge) != 2 or edge[0] not in plan_nodes or edge[1] not in plan_nodes:
                    problems.append(f"invalid required edge or missing node: {edge}")
                elif edge[1] not in next(node for node in plan["nodes"] if node["id"] == edge[0]).get("depends_on", []):
                    problems.append(f"plan missing dependency edge: {edge[0]} -> {edge[1]}")
            if case.get("require_acyclic", True) and plan.get("graph_errors"):
                problems.append(f"plan graph errors: {plan['graph_errors']}")
            if problems:
                failures.append({"capability_id": cid, "task": task, "problems": problems, "route_query": route.query, "route_workflows": sorted(actual_bundles), "plan_nodes": sorted(plan_nodes)})
    return {"matrix": str(matrix_path), "checked": checked, "catalog_workflows": len(workflow_ids),
            "workflow_contract_declarations_checked": len(workflow_records) * 4,
            "workflow_evidence_anchor_coverage": {"covered": len(workflow_ids & anchored_workflow_ids), "total": len(workflow_ids), "missing": missing_anchor_coverage},
            "workflow_route_coverage": {"covered": len(workflow_ids & capability_workflow_ids), "total": len(workflow_ids),
                                        "missing": missing_route_coverage, "unknown_capability_workflows": unknown_capability_workflows},
            "scientific_completeness_proven": False,
            "scientific_completeness_limit": "Automated checks verify declared workflow fields, registered route coverage, retrieval anchors, and named regression assertions only; they do not establish scientific completeness for an individual workflow or arbitrary method composition.",
            "composition_cases_checked": composition_checked,
            "composition_gates_checked": composition_gates_checked,
            "composition_registry_entries": len(composition_registry.get("entries", [])),
            "composition_registry_scope": composition_registry.get("policy"),
            "scope": "declared workflow field integrity and route coverage, evidence-pool anchors, explicit source requirements, and named workflow regression assertions; multi-workflow plans remain blocked for model interface review. This does not prove scientific completeness, convergence, or physical adequacy.",
            "failures": failures, "status": "passed" if not failures else "failed"}


def _check_plan_assertions(problems: list[str], assertions: dict, plan: dict, plan_nodes: set[str], plan_workflows: set[str], prefix: str) -> None:
    for expected in assertions.get("required_workflows", []):
        if expected not in plan_workflows:
            problems.append(f"{prefix}plan missing workflow: {expected}")
    for required in assertions.get("required_nodes", []):
        if required not in plan_nodes:
            problems.append(f"{prefix}plan missing node: {required}")
    for forbidden in assertions.get("forbidden_nodes", []):
        if forbidden in plan_nodes:
            problems.append(f"{prefix}plan contains forbidden node: {forbidden}")
    for blocker in assertions.get("required_blockers", []):
        if not any(str(blocker).casefold() in str(item).casefold() for item in plan.get("blocking_unknowns", [])):
            problems.append(f"{prefix}plan missing blocker: {blocker}")
    for conflict in assertions.get("required_conflicts", []):
        if conflict not in {item.get("id") for item in plan.get("method_conflicts", [])}:
            problems.append(f"{prefix}plan missing method conflict: {conflict}")
    for negative in assertions.get("negative", []):
        if negative == "bse_only_no_gw" and "response:gw" in plan_nodes:
            problems.append(f"{prefix}negative assertion failed: BSE-only plan includes a new GW stage")
        elif negative not in {"bse_only_no_gw"}:
            problems.append(f"{prefix}unknown negative assertion: {negative}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    report = audit(args.root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
