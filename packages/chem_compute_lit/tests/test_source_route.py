from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_lit.source_quality import (
    SourceQualityGate,
    SourceQualityGateRequest,
    evaluate_source_quality_gate,
)
from chem_compute_lit.source_route import (
    SourceRoutePackage,
    SourceRouteRequest,
    build_source_route_package,
)

_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "lit" / "source_route_minimal.json"
)


def _source_route_request() -> dict[str, object]:
    return json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))


def test_build_source_route_package_records_candidates_and_no_claim_boundary() -> None:
    request = SourceRouteRequest.model_validate(_source_route_request())
    package = build_source_route_package(request)

    assert isinstance(package, SourceRoutePackage)
    assert package.route_id == "source-route.co2.adsorption"
    assert package.source_route_package_id == "source-route.co2.adsorption"
    assert package.research_question_ref == "rq.mission.adsorption.co2.ni111"
    assert package.query_context_ref == "rq.mission.adsorption.co2.ni111"
    assert package.provider_candidates == ["provider.crossref", "provider.openalex"]
    assert package.selected_provider_ref == "provider.crossref"
    assert package.entitlement_required is False
    assert package.quality_policy_ref == "source-quality.default"
    assert package.output_kind == "source_route_package"
    assert [candidate["source_ref"] for candidate in package.source_candidates] == [
        "doi:10.1038/s41929-023-01008-0",
        "doi:10.1021/example-editorial",
        "docs:vasp-incar",
    ]
    assert package.tool_capability_refs == ["tool-audit:crossref", "tool-audit:vasp-docs"]
    assert package.old_project_refs == ["legacy.ml.literature.source_route"]
    assert package.evidence_ceiling == "background_only"
    assert package.no_claim_boundary is True
    assert package.forbidden_outputs == [
        "RunHandle",
        "remote_submit_receipt",
        "accepted_claim",
        "scientific_conclusion",
        "capability_promoted",
        "final_success",
    ]


def test_source_route_package_records_source_policy_fields_and_rejection_reason() -> None:
    request = _source_route_request()
    source_candidates = list(request["source_candidates"])
    source_candidates[1] = {
        **source_candidates[1],
        "source_type": "news",
        "evidence_role": "parameter",
    }
    request["source_candidates"] = source_candidates

    package = build_source_route_package(request)

    primary_source = package.source_candidates[0]
    assert primary_source["source_class"] == "primary_research"
    assert primary_source["access_limit"] == "metadata_only"
    assert primary_source["evidence_level"] == "primary_candidate"
    assert primary_source["rejection_reason"] == ""

    rejected_source = package.source_candidates[1]
    assert rejected_source["source_class"] == "background_only"
    assert rejected_source["access_limit"] == "metadata_only"
    assert rejected_source["evidence_level"] == "background_only"
    assert (
        rejected_source["rejection_reason"]
        == "background_only_source_cannot_support_claim_evidence"
    )


def test_evaluate_source_quality_gate_rejects_background_only_parameter_sources() -> None:
    package = build_source_route_package(_source_route_request())
    request = SourceQualityGateRequest(route_package=package)
    gate = evaluate_source_quality_gate(request)

    assert isinstance(gate, SourceQualityGate)
    assert gate.gate_id == "source-quality.source-route.co2.adsorption"
    assert gate.status == "blocked"
    assert gate.accepted_source_refs == [
        "doi:10.1038/s41929-023-01008-0",
        "docs:vasp-incar",
    ]
    assert gate.rejected_source_refs == ["doi:10.1021/example-editorial"]
    assert gate.background_only_source_refs == ["doi:10.1021/example-editorial"]
    assert gate.parameter_evidence_source_refs == ["docs:vasp-incar"]
    assert gate.quality_flags == [
        "background_only_parameter_source_rejected",
        "parameter_evidence_available",
    ]
    assert gate.no_claim_boundary is True
    assert gate.forbidden_outputs == package.forbidden_outputs


def test_source_route_package_rejects_missing_required_fields() -> None:
    with pytest.raises(ValueError, match="provider_candidates must be non-empty"):
        build_source_route_package(
            {
                "route_id": "source-route.invalid",
                "research_question_ref": "rq.invalid",
                "query_intent": "Find sources",
                "provider_candidates": [],
                "source_candidates": [{"source_ref": "doi:example", "source_type": "review"}],
            }
        )


def test_source_quality_gate_reports_parameter_evidence_gap() -> None:
    package = build_source_route_package(
        {
            "route_id": "source-route.parameter-gap",
            "research_question_ref": "rq.parameter-gap",
            "query_intent": "Find parameter evidence",
            "provider_candidates": ["provider.crossref"],
            "source_candidates": [
                {
                    "source_ref": "doi:10.1021/background-review",
                    "source_type": "review",
                    "evidence_role": "parameter",
                }
            ],
        }
    )

    gate = evaluate_source_quality_gate({"route_package": package})

    assert gate.status == "blocked"
    assert gate.accepted_source_refs == []
    assert gate.parameter_evidence_source_refs == []
    assert "parameter_evidence_gap" in gate.quality_flags


def test_source_quality_gate_allows_background_context_when_parameter_evidence_exists() -> None:
    request = _source_route_request()
    source_candidates = list(request["source_candidates"])
    source_candidates[1] = {
        **source_candidates[1],
        "evidence_role": "background",
    }
    request["source_candidates"] = source_candidates
    package = build_source_route_package(request)

    gate = evaluate_source_quality_gate({"route_package": package})

    assert gate.status == "pass"
    assert gate.background_only_source_refs == ["doi:10.1021/example-editorial"]
    assert "background_only_parameter_source_rejected" not in gate.quality_flags
    assert gate.parameter_evidence_source_refs == ["docs:vasp-incar"]
