from __future__ import annotations

import math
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
            "Flag elements outside a small common-element list; heuristic only, no basis/ECP recommendation or validation.",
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
            "Return an uncalibrated atom/method/basis heuristic score, not a memory, cost or runtime prediction.",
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
    return boundary(
        {
            "elements": elements,
            "elements_outside_common_list": heavy,
            "recommendations": [],
            "risk": "REVIEW" if heavy else "NOT_ASSESSED",
            "assessment_scope": "common_element_list_heuristic_only",
            "method_suitability_verified": False,
            "missing_checks": [
                "basis_coverage",
                "ecp_core_electrons",
                "charge_and_spin",
                "relativistic_treatment",
                "property_and_convergence",
            ],
        },
        status="ok",
    )


def method_advisor_resource_risk(arguments: JsonDict) -> JsonDict:
    atoms = int(arguments.get("atom_count") or 0)
    memory = arguments.get("memory_gb")
    cores = arguments.get("nprocshared")
    if (
        atoms <= 0
        or atoms > 1_000_000
        or (memory is not None and (not math.isfinite(float(memory)) or float(memory) <= 0))
        or (cores is not None and (isinstance(cores, bool) or int(cores) <= 0))
    ):
        return boundary({"blockers": ["invalid_resource_inputs"]}, status="BLOCK")
    method = str(arguments.get("method") or "").lower()
    basis = str(arguments.get("basis") or "").lower()
    score = atoms
    if "mp2" in method or "ccsd" in method:
        score *= 8
    if "def2tz" in basis or "6-311" in basis:
        score *= 2
    risk = "LOW" if score < 80 else "REVIEW" if score < 250 else "HIGH"
    return boundary(
        {
            "risk": risk,
            "cost_score": score,
            "assessment_scope": "uncalibrated_size_heuristic_only",
            "score_units": "arbitrary",
            "runtime_estimated": False,
            "memory_estimated": False,
            "warnings": [
                "Score does not predict runtime, memory, convergence or method suitability."
            ],
        },
        status="ok",
    )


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
