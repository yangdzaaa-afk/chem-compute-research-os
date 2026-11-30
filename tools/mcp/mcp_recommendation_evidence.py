"""Source quality assessment for externally supplied engine recommendations."""
from __future__ import annotations

from chem_mcp_shared import JsonDict
from mcp_campaign_tools import normalize_candidate_token
from mcp_operation_values import optional_string as optional_string


def evaluate_external_recommendation_evidence(
    *,
    engine: str,
    task_family: str,
    external_results: object,
) -> JsonDict:
    candidates = normalize_external_evidence_results(external_results)
    if not candidates:
        return {
            "status": "PENDING_EXTERNAL_EVIDENCE",
            "raw_gate_status": None,
            "gate_backend": "none",
            "accepted_source_refs": [],
            "rejected_source_refs": [],
            "background_only_source_refs": [],
            "method_evidence_source_refs": [],
            "parameter_evidence_source_refs": [],
            "quality_flags": ["external_evidence_not_supplied"],
            "normalized_sources": [],
            "no_claim_boundary": True,
        }
    route_id = f"recommendation.{engine}.{normalize_candidate_token(task_family)}"
    try:
        from chem_compute_lit import build_source_route_package, evaluate_source_quality_gate

        route_package = build_source_route_package(
            {
                "route_id": route_id,
                "research_question_ref": "mcp.recommend_engine_settings",
                "query_intent": "parameter_and_method_evidence",
                "provider_candidates": [
                    "codex_web_search",
                    "firecrawl_page_extraction",
                    "crossref_metadata",
                    "openalex_metadata",
                    "semantic_scholar_metadata",
                ],
                "source_candidates": candidates,
                "tool_capability_refs": ["chem_compute_recommend_engine_settings"],
            }
        )
        gate = evaluate_source_quality_gate({"route_package": route_package})
        gate_payload = gate.model_dump()
        gate_backend = "chem_compute_lit.source_quality"
    except Exception as exc:  # pragma: no cover - defensive fallback for installed-tool drift.
        gate_payload = fallback_source_quality_gate(route_id=route_id, candidates=candidates)
        gate_payload["fallback_error"] = str(exc)
        gate_backend = "local_fallback"
    parameter_refs = list(gate_payload.get("parameter_evidence_source_refs") or [])
    rejected_refs = list(gate_payload.get("rejected_source_refs") or [])
    if parameter_refs and rejected_refs:
        status = "WARN"
    elif parameter_refs:
        status = "PASS"
    else:
        status = "BLOCK"
    return {
        "status": status,
        "raw_gate_status": gate_payload.get("status"),
        "gate_backend": gate_backend,
        "accepted_source_refs": list(gate_payload.get("accepted_source_refs") or []),
        "rejected_source_refs": rejected_refs,
        "background_only_source_refs": list(gate_payload.get("background_only_source_refs") or []),
        "method_evidence_source_refs": list(gate_payload.get("method_evidence_source_refs") or []),
        "parameter_evidence_source_refs": parameter_refs,
        "quality_flags": list(gate_payload.get("quality_flags") or []),
        "normalized_sources": candidates,
        "no_claim_boundary": True,
    }


def normalize_external_evidence_results(external_results: object) -> list[JsonDict]:
    if not isinstance(external_results, list):
        return []
    candidates: list[JsonDict] = []
    for index, item in enumerate(external_results, start=1):
        if not isinstance(item, dict):
            continue
        source_ref = (
            optional_string(
                item.get("source_ref") or item.get("source_id") or item.get("id") or item.get("url")
            )
            or f"external-source-{index}"
        )
        source_type = normalize_source_type(item.get("source_type") or item.get("type"))
        evidence_role = normalize_evidence_role(item.get("evidence_role") or item.get("role"))
        candidate: JsonDict = {
            "source_ref": source_ref,
            "source_type": source_type,
            "evidence_role": evidence_role,
        }
        for key in ["title", "url", "doi", "provider", "supports", "retrieved_at", "notes"]:
            if key in item:
                candidate[key] = item[key]
        candidates.append(candidate)
    return candidates


def normalize_source_type(value: object) -> str:
    text = str(value or "unknown").strip().lower().replace("_", "-")
    aliases = {
        "official-docs": "official-documentation",
        "official-document": "official-documentation",
        "documentation": "official-documentation",
        "method-paper": "methods-paper",
        "paper": "journal-article",
        "article": "journal-article",
        "journal_article": "journal-article",
    }
    return aliases.get(text, text or "unknown")


def normalize_evidence_role(value: object) -> str:
    text = str(value or "background").strip().lower().replace("_", "-")
    if text in {"parameter", "method", "background"}:
        return text
    return "background"


def fallback_source_quality_gate(*, route_id: str, candidates: list[JsonDict]) -> JsonDict:
    background_types = {
        "editorial",
        "comment",
        "news",
        "news-item",
        "news & views",
        "review",
        "magazine",
    }
    parameter_types = {
        "journal-article",
        "methods-paper",
        "official-documentation",
        "official-standard",
        "dataset",
        "preprint",
    }
    accepted: list[str] = []
    rejected: list[str] = []
    background: list[str] = []
    method: list[str] = []
    parameter: list[str] = []
    for candidate in candidates:
        source_ref = str(candidate["source_ref"])
        source_type = str(candidate["source_type"])
        role = str(candidate.get("evidence_role") or "background")
        if source_type in background_types:
            background.append(source_ref)
            if role in {"method", "parameter"}:
                rejected.append(source_ref)
            continue
        accepted.append(source_ref)
        if role == "method":
            method.append(source_ref)
        if role == "parameter" and source_type in parameter_types:
            parameter.append(source_ref)
    flags: list[str] = []
    if rejected and background:
        flags.append("background_only_parameter_source_rejected")
    flags.append("parameter_evidence_available" if parameter else "parameter_evidence_gap")
    return {
        "gate_id": f"source-quality.{route_id}",
        "route_package_ref": route_id,
        "status": "blocked" if "parameter_evidence_gap" in flags or rejected else "pass",
        "accepted_source_refs": accepted,
        "rejected_source_refs": rejected,
        "background_only_source_refs": background,
        "method_evidence_source_refs": method,
        "parameter_evidence_source_refs": parameter,
        "quality_flags": flags,
    }


def build_recommendation_evidence_fusion(source_quality: JsonDict) -> JsonDict:
    accepted_parameter_refs = list(source_quality.get("parameter_evidence_source_refs") or [])
    accepted_method_refs = list(source_quality.get("method_evidence_source_refs") or [])
    rejected_refs = list(source_quality.get("rejected_source_refs") or [])
    return {
        "mode": "external_evidence_quality_gate_plus_engine_delegate",
        "accepted_external_parameter_evidence_count": len(accepted_parameter_refs),
        "accepted_external_method_evidence_count": len(accepted_method_refs),
        "rejected_external_evidence_count": len(rejected_refs),
        "accepted_external_parameter_evidence_refs": accepted_parameter_refs,
        "accepted_external_method_evidence_refs": accepted_method_refs,
        "rejected_external_evidence_refs": rejected_refs,
        "engine_delegate_evidence_is_review_guidance_only": True,
    }
