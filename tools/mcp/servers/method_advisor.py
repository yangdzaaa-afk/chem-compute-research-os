from __future__ import annotations

import os
import sys
from pathlib import Path

from chem_mcp_shared import JsonDict, ToolSpec, object_schema

PROJECT_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[3]
).resolve()
GAUSSIAN_SRC = PROJECT_ROOT / "packages" / "chem_compute_gaussian" / "src"


def load_gaussian_toolkit():
    if str(GAUSSIAN_SRC) not in sys.path:
        sys.path.insert(0, str(GAUSSIAN_SRC))
    from chem_compute_gaussian import toolkit as gaussian_toolkit

    return gaussian_toolkit


toolkit = load_gaussian_toolkit()


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            "method_advisor_profile",
            "Return method advisor boundaries.",
            object_schema({}),
            method_advisor_profile,
        ),
        ToolSpec(
            "method_advisor_audit_gaussian_route",
            "Audit a Gaussian route using shared Gaussian audit logic.",
            object_schema({"route": {"type": "string"}}, required=["route"]),
            method_advisor_audit_gaussian_route,
        ),
        ToolSpec(
            "method_advisor_recommend_basis",
            "Recommend basis/ECP risk class for elements.",
            object_schema(
                {
                    "elements": {"type": "array", "items": {"type": "string"}},
                    "method": {"type": "string"},
                }
            ),
            method_advisor_recommend_basis,
        ),
        ToolSpec(
            "method_advisor_resource_risk",
            "Assess Gaussian resource risk from atoms/method/basis.",
            object_schema(
                {
                    "atom_count": {"type": "integer"},
                    "method": {"type": "string"},
                    "basis": {"type": "string"},
                    "nprocshared": {"type": "integer"},
                    "memory_gb": {"type": "number"},
                }
            ),
            method_advisor_resource_risk,
        ),
        ToolSpec(
            "method_advisor_missing_evidence",
            "List missing evidence for a proposed method.",
            object_schema(
                {
                    "evidence_refs": {"type": "array", "items": {"type": "string"}},
                    "required_refs": {"type": "array", "items": {"type": "string"}},
                }
            ),
            method_advisor_missing_evidence,
        ),
    ]


def method_advisor_profile(_arguments: JsonDict) -> JsonDict:
    return boundary(
        {"tools": [tool.name for tool in tools()], "not_owner": "MethodDecision"}, status="ok"
    )


def method_advisor_audit_gaussian_route(arguments: JsonDict) -> JsonDict:
    result = toolkit.audit_route(arguments)
    result["advisor_boundary"] = "recommendation only; MethodDecision remains authoritative"
    return result


def method_advisor_recommend_basis(arguments: JsonDict) -> JsonDict:
    elements = [str(element) for element in arguments.get("elements") or []]
    heavy = [
        element
        for element in elements
        if element.lower() not in {"h", "c", "n", "o", "f", "p", "s", "cl", "br", "i"}
    ]
    recommendations = []
    if heavy:
        recommendations.append("use_def2_or_genecp_and_verify_ecp_for_heavy_elements")
    else:
        recommendations.append("split_valence_polarized_basis_is_reasonable_starting_point")
    return boundary(
        {
            "elements": elements,
            "recommendations": recommendations,
            "risk": "REVIEW" if heavy else "LOW",
        },
        status="ok",
    )


def method_advisor_resource_risk(arguments: JsonDict) -> JsonDict:
    atoms = int(arguments.get("atom_count") or 0)
    method = str(arguments.get("method") or "").lower()
    basis = str(arguments.get("basis") or "").lower()
    score = atoms
    if "mp2" in method or "ccsd" in method:
        score *= 8
    if "def2tz" in basis or "6-311" in basis:
        score *= 2
    risk = "LOW" if score < 80 else "REVIEW" if score < 250 else "HIGH"
    return boundary({"risk": risk, "cost_score": score}, status="ok")


def method_advisor_missing_evidence(arguments: JsonDict) -> JsonDict:
    evidence = {str(ref) for ref in arguments.get("evidence_refs") or []}
    required = [str(ref) for ref in arguments.get("required_refs") or []]
    missing = [ref for ref in required if ref not in evidence]
    return boundary({"missing": missing}, status="PASS" if not missing else "BLOCK")


def boundary(payload: JsonDict, *, status: str) -> JsonDict:
    return {
        "status": status,
        "scheduler_completed": None,
        "gaussian_normal_termination": None,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "side_effect_level": "P0_readonly",
        "warnings": payload.pop("warnings", []),
        "blockers": payload.pop("blockers", []),
        "input_refs": payload.pop("input_refs", []),
        "output_refs": payload.pop("output_refs", []),
        "provenance": {
            "engine": "chem-method-advisor",
            "boundary": "advice only; not MethodDecision owner",
        },
        **payload,
    }
