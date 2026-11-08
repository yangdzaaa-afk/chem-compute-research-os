#!/usr/bin/env python3
"""Produce a conditional scientific DAG; never launch VASP or a scheduler."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vasp_brain.planner import assess_plan_readiness, build_workflow_plan
from vasp_brain.review import review_interpretation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True)
    parser.add_argument("--vasp-version", help="Exact version/build; overrides context.vasp_version")
    parser.add_argument("--context", type=Path, help="JSON object with settings, evidence, choices and completed step evidence")
    args = parser.parse_args()
    context = json.loads(args.context.read_text(encoding="utf-8")) if args.context else {}
    build_identity = context.get("vasp_build_identity")
    version = args.vasp_version or context.get("vasp_version") or (build_identity or {}).get("version") or "unknown"
    plan = build_workflow_plan(args.task, settings=context.get("settings"), evidence=context.get("evidence"), choices=context.get("choices"), scientific_context=context.get("scientific_context"), vasp_version=version, vasp_build_identity=build_identity)
    result = {"plan": plan, "readiness": assess_plan_readiness(plan, context.get("completed"))}
    result["version_context"] = {
        "value": version,
        "source": "cli" if args.vasp_version else ("context" if context.get("vasp_version") else ("build_identity" if build_identity else "unknown")),
        "build_identity_status": "complete_declaration_unverified" if plan["vasp_build_identity_check"].get("valid") else ("not_required" if plan["vasp_build_identity_check"].get("status") == "not_required" else "blocking_unknown"),
    }
    if "interpretation" in context:
        result["interpretation_review"] = review_interpretation(args.task, context["interpretation"])
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
