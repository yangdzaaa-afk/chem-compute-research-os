#!/usr/bin/env python3
"""Run local release gates without VASP, a scheduler, or network access."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.rules import load_json_records, validate_rules, validate_workflows

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src"

REQUIRED = (
    "SKILL.md",
    "user_profile.md",
    "NOTICE",
    "agents/openai.yaml",
    "references/contracts.md",
    "references/version-source-state.json",
    "references/source-metadata-status.json",
    "references/corpus-inventory.json",
    "references/evidence/vasp-known-issues-112-114.md",
    "references/evidence/vasp-changelog-6.6.1-snapshot.md",
    "references/evidence/vasp-toolchains-6.6.1-snapshot.md",
    "references/decision-rules/core.json",
    "references/workflows/catalog.json",
    "references/workflow-quality-review.md",
    "references/workflows/composition-review-registry.json",
    "references/cases/curated-cases.json",
    "references/source-manifest.json",
    "references/expanded-source-manifest.json",
    "references/advanced-workflows.md",
    "references/fundamentals.md",
    "references/terminology.md",
    "references/teaching-cards.md",
    "references/capability-matrix.json",
    "references/vasp-version-matrix.json",
    "references/adversarial-audit.md",
    "index/vasp_knowledge.manifest.json",
    "scripts/build_index.py",
    "scripts/query_index.py",
    "scripts/check_inputs.py",
    "scripts/observe_vasp.py",
    "scripts/benchmark_resources.py",
    "scripts/update_sources.py",
    "scripts/audit_capabilities.py",
    "scripts/audit_version_sources.py",
    "scripts/inventory_corpus.py",
    "scripts/check_response_contract.py",
    "tests/test_response_contract_cli.py",
    "tests/test_version_source_audit.py",
    "assets/corpus.jsonl.gz",
    "assets/corpus.jsonl.manifest.json",
    "scripts/plan_workflow.py",
    "references/planning-semantics.md",
    "references/workflows/method-conflicts.json",
    "src/vasp_brain/review.py",
    "src/vasp_brain/predicates.py",
    "src/vasp_brain/stages.py",
    "src/vasp_brain/geometry.py",
    "src/vasp_brain/runtime.py",
    "scripts/check_geometry.py",
    "scripts/review_runtime.py",
    "tests/test_geometry_runtime_gates.py",
    "tests/test_gate_adversarial_regressions.py",
)
FORBIDDEN_FILE_NAMES = {"potcar", "potcar.spec", "vasp_std", "vasp_gam", "vasp_ncl"}


def database_content_sha256(path: Path) -> str:
    """Hash logical index contents, independent of SQLite page layout."""

    digest = hashlib.sha256()

    def update(value: object) -> None:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)

    with sqlite3.connect(path) as connection:
        for sql in (
            "SELECT type, name, sql FROM sqlite_master WHERE type IN ('table', 'index', 'trigger', 'view') ORDER BY type, name",
            "SELECT source_id, url, title, source_type, content_hash, license, retrieved_at FROM sources ORDER BY source_id",
            "SELECT doc_id, path, title, body, source_id, url, source_type, tags, errors, workflow, versions, applicability, status, content_hash FROM documents ORDER BY doc_id",
            "SELECT path, action, reason FROM audit ORDER BY path, action, reason",
        ):
            for row in connection.execute(sql):
                update(row)
    return digest.hexdigest()


def validate(root: Path) -> dict[str, object]:
    missing = [path for path in REQUIRED if not (root / path).exists()]
    restricted = [str(path.relative_to(root)) for path in root.rglob("*") if path.is_file() and path.name.lower() in FORBIDDEN_FILE_NAMES]
    rules = load_json_records(root / "references/decision-rules/core.json", "rules")
    workflows = load_json_records(root / "references/workflows/catalog.json", "workflows")
    source_manifest = json.loads((root / "references/source-manifest.json").read_text(encoding="utf-8"))
    version_matrix = json.loads((root / "references/vasp-version-matrix.json").read_text(encoding="utf-8"))
    errors = list(validate_rules(rules)) + list(validate_workflows(workflows))
    metadata_unknowns = {}
    conflict_path = root / "references/workflows/method-conflicts.json"
    if conflict_path.exists():
        conflicts = json.loads(conflict_path.read_text(encoding="utf-8")).get("rules", [])
        ids = [item.get("id") for item in conflicts]
        if len(ids) != len(set(ids)):
            errors.append("duplicate method conflict IDs")
        for conflict in conflicts:
            if not all(conflict.get(key) for key in ("id", "requires_all", "affected", "resolution", "references", "sources")):
                errors.append("method conflict lacks conditions, resolution or evidence")
            for condition in conflict.get("checks", []):
                if not condition.get("tag") or condition.get("op") not in {"eq", "contains", "lt", "present"}:
                    errors.append("invalid method conflict predicate: " + str(conflict.get("id")))
            for reference in conflict.get("references", []):
                if not (root / reference).is_file():
                    errors.append("method conflict reference missing: " + reference)
    composition_registry = json.loads((root / "references/workflows/composition-review-registry.json").read_text(encoding="utf-8"))
    if not composition_registry.get("schema_version") or not composition_registry.get("policy"):
        errors.append("composition review registry lacks schema or scope policy")
    composition_ids = [item.get("case_id") for item in composition_registry.get("entries", [])]
    if len(composition_ids) != len(set(composition_ids)):
        errors.append("composition registry has duplicate case IDs")
    for entry in composition_registry.get("entries", []):
        if not entry.get("case_id") or len(entry.get("workflow_ids", [])) < 2 or not entry.get("coverage"):
            errors.append("composition registry entry lacks case, workflows or coverage")
        if entry.get("review_status") != "regression_case_only":
            errors.append(f"composition registry cannot auto-certify scientific completeness: {entry.get('case_id')}")
    if not source_manifest.get("schema_version"):
        errors.append("source manifest lacks schema_version")
    if not version_matrix.get("schema_version") or not isinstance(version_matrix.get("records"), list):
        errors.append("version matrix lacks schema_version or records")
    version_state = json.loads((root / "references/version-source-state.json").read_text(encoding="utf-8"))
    for record in version_state.get("sources", []):
        for field in ("revision_id", "evidence_sha256", "page_title"):
            if not record.get(field):
                errors.append(f"version source {record.get('source_id')}: missing {field}")
    if not (root / "index/vasp_knowledge.sqlite3").exists():
        errors.append("packaged knowledge index is missing")
    index_path = root / "index/vasp_knowledge.sqlite3"
    manifest_path = root / "index/vasp_knowledge.manifest.json"
    if not manifest_path.exists():
        errors.append("packaged knowledge index manifest is missing")
    else:
        try:
            index_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_database = str(index_manifest.get("database", ""))
            if not manifest_database or Path(manifest_database).is_absolute():
                errors.append("knowledge index manifest contains a nonportable database path")
            digest = hashlib.sha256(index_path.read_bytes()).hexdigest()
            if digest != index_manifest.get("database_sha256"):
                errors.append("knowledge index sha256 does not match its manifest")
            expected_content_digest = index_manifest.get("database_content_sha256")
            if expected_content_digest and database_content_sha256(index_path) != expected_content_digest:
                errors.append("knowledge index logical content hash does not match its manifest")
            with sqlite3.connect(index_path) as connection:
                integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
                count = connection.execute("SELECT count(*) FROM documents").fetchone()[0]
                for row in connection.execute("SELECT body, content_hash FROM documents"):
                    if hashlib.sha256(row[0].encode()).hexdigest() != row[1]:
                        errors.append("indexed body content hash mismatch")
                        break
                source_count = connection.execute("SELECT count(*) FROM sources").fetchone()[0]
                orphan_count = connection.execute("SELECT count(*) FROM documents d LEFT JOIN sources s USING(source_id) WHERE s.source_id IS NULL").fetchone()[0]
                absolute_paths = connection.execute("SELECT count(*) FROM documents WHERE path LIKE '/%' OR path LIKE '_:\\%'").fetchone()[0]
                if orphan_count or absolute_paths:
                    errors.append("index contains missing sources or nonportable absolute paths")
                if source_count != index_manifest.get("sources"):
                    errors.append("knowledge index source count mismatch")
                for field in ("license", "retrieved_at"):
                    metadata_unknowns[field] = connection.execute(f"SELECT count(*) FROM sources WHERE {field} IS NULL OR {field}='' OR {field} LIKE 'unknown%'").fetchone()[0]
                connection.execute("INSERT INTO documents_fts(documents_fts, rank) VALUES ('integrity-check', 1)")
            if integrity != "ok":
                errors.append(f"knowledge index integrity check failed: {integrity}")
            if count != index_manifest.get("indexed"):
                errors.append("knowledge index document count does not match its manifest")
        except (OSError, json.JSONDecodeError, sqlite3.Error) as exc:
            errors.append(f"knowledge index manifest validation failed: {exc}")
    errors.extend(f"missing required path: {path}" for path in missing)
    errors.extend(f"restricted file present: {path}" for path in restricted)
    corpus_path = root / "assets/corpus.jsonl.gz"
    if corpus_path.exists():
        corpus_manifest = json.loads(corpus_path.with_suffix(".manifest.json").read_text())
        if hashlib.sha256(corpus_path.read_bytes()).hexdigest() != corpus_manifest["sha256"]:
            errors.append("portable corpus hash mismatch")
    source_status = json.loads((root / "references/source-metadata-status.json").read_text(encoding="utf-8"))
    metadata_snapshot = source_status.get("latest_local_audit", {})
    expected_unknowns = metadata_snapshot.get("raw_unknown_field_counts", {})
    if metadata_unknowns and expected_unknowns and metadata_unknowns != expected_unknowns:
        errors.append("source metadata snapshot counts do not match the packaged index; refresh references/source-metadata-status.json")
    inventory_path = root / "references/corpus-inventory.json"
    if inventory_path.exists():
        try:
            inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
            runtime = inventory.get("runtime_index", {})
            with sqlite3.connect(index_path) as connection:
                inventory_docs = connection.execute("SELECT count(*) FROM documents").fetchone()[0]
                inventory_sources = connection.execute("SELECT count(*) FROM sources").fetchone()[0]
            if runtime.get("documents") != inventory_docs or runtime.get("sources_table") != inventory_sources:
                errors.append("corpus inventory does not match packaged SQLite counts")
            corpus_manifest = json.loads(corpus_path.with_suffix(".manifest.json").read_text(encoding="utf-8"))
            snapshot = inventory.get("runtime_corpus_snapshot", {})
            if snapshot.get("compressed_jsonl_records") != corpus_manifest.get("documents"):
                errors.append("corpus inventory does not match portable corpus manifest")
        except (OSError, json.JSONDecodeError):
            errors.append("corpus inventory is not valid JSON")
    capability_matrix = json.loads((root / "references/capability-matrix.json").read_text(encoding="utf-8"))
    capability_workflows = {
        str(item.get("workflow_id", "")) for item in capability_matrix.get("capabilities", [])
        if item.get("route_kind", "scientific_workflow") != "knowledge_answer"
    }
    workflow_ids = {str(item.get("workflow_id", "")) for item in workflows}
    missing_workflow_routes = sorted(workflow_ids - capability_workflows)
    unknown_workflow_routes = sorted(capability_workflows - workflow_ids)
    if missing_workflow_routes:
        errors.append("workflow catalog entries lack a capability regression route: " + ", ".join(missing_workflow_routes))
    if unknown_workflow_routes:
        errors.append("capability matrix references workflows absent from catalog: " + ", ".join(unknown_workflow_routes))
    composition_cases = capability_matrix.get("composition_cases", [])
    case_ids = [item.get("case_id") for item in composition_cases]
    if len(case_ids) < 5 or len(case_ids) != len(set(case_ids)):
        errors.append("capability matrix must contain at least five uniquely named composition cases")
    for case in composition_cases:
        if not all(case.get(key) for key in ("case_id", "task", "required_nodes")):
            errors.append("composition case lacks an ID, task, or node assertions: " + str(case.get("case_id")))
    missing_registry_cases = sorted(set(composition_ids) - set(case_ids))
    if missing_registry_cases:
        errors.append("composition registry references unknown regression cases: " + ", ".join(missing_registry_cases))
    return {"root": str(root.resolve()), "required_paths": len(REQUIRED), "rules": len(rules), "workflows": len(workflows), "workflow_route_coverage": {"covered": len(workflow_ids & capability_workflows), "total": len(workflow_ids), "missing": missing_workflow_routes, "unknown": unknown_workflow_routes}, "scientific_completeness_proven": False, "capability_scope": "route and workflow declaration coverage do not prove scientific completeness or arbitrary method compatibility", "capability_count": len(capability_matrix.get("capabilities", [])), "composition_cases": len(composition_cases), "runtime_code_reuse": len(source_manifest.get("runtime_code_reuse", [])), "source_metadata_unknown_counts": metadata_unknowns, "source_metadata_policy_snapshot": metadata_snapshot, "redistribution_warning": "internal release validation does not grant redistribution rights; review each source license before public redistribution", "metadata_scope": "unknown license/date fields are reported, not silently certified", "errors": errors, "status": "passed" if not errors else "failed"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    report = validate(args.root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
