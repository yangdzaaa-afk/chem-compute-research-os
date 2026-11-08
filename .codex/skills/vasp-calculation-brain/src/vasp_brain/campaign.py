"""Evidence-linked state and reaction bookkeeping, not autonomous chemistry."""
from __future__ import annotations

import math
from typing import Any

from .evidence_manifest import audit_evidence_manifest


def _reviewed(record: Any) -> bool:
    return isinstance(record, dict) and record.get("status") == "supported" and bool(record.get("evidence_ids")) and bool(record.get("basis"))


def _finite(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def audit_campaign(data: dict) -> dict:
    """Audit an explicitly supplied ledger; missing physical evidence stays unknown.

    All energies are eV per declared reaction event. Identity, constraints and
    chemical interpretation remain evidence-backed calling-model judgments.
    """
    findings, state_results, edge_results = [], [], []

    def flag(code, subject, detail):
        findings.append({"code": code, "subject": subject, "detail": detail})

    states = {}
    for row in data.get("states", []):
        sid = row.get("id")
        if not sid or sid in states:
            flag("STATE_ID_INVALID", sid, "State IDs must be unique and nonempty.")
            continue
        states[sid] = row
        gaps = []
        if "evidence_manifest" in row:
            integrity = audit_evidence_manifest(row["evidence_manifest"])
            if integrity["status"] != "declared_integrity_checked":
                gaps.append("evidence_manifest_integrity")
                flag("EVIDENCE_MANIFEST_REQUIRES_REVIEW", sid, integrity["findings"])
        identity = row.get("identity_review", {})
        if not _reviewed(identity) or identity.get("relation") not in {"matches_target", "relabelled_branch"}:
            gaps.append("chemical_identity")
        if identity.get("relation") == "relabelled_branch" and not identity.get("actual_label"):
            gaps.append("actual_branch_label")
        for name in ("pairing_review", "constraint_review", "numerical_review", "thermochemistry_review"):
            if not _reviewed(row.get(name)):
                gaps.append(name)
        selected = row.get("selected", {})
        for stage in ("relax", "static", "frequency"):
            record = selected.get(stage, {})
            if not record.get("source") or not record.get("geometry_id") or not record.get("evidence_ids"):
                gaps.append("selected_" + stage)
        if not row.get("target_label"):
            gaps.append("target_label")
        # Never replace an old candidate merely because a replacement was generated.
        candidates = row.get("candidates", [])
        reusable = [c["id"] for c in candidates if c.get("id") and _reviewed(c.get("reuse_review"))]
        pending = [c["id"] for c in candidates if c.get("id") and c.get("status") == "in_progress"]
        action = "reuse_reviewed_candidate" if reusable else ("inspect_in_progress_before_duplicate" if pending else "targeted_evidence_or_repair")
        state_results.append({"id": sid, "status": "requires_review" if gaps else "evidence_linked",
                              "gaps": gaps, "candidate_action": action,
                              "candidate_ids": reusable or pending,
                              "recompute_authorized": False})
        for gap in gaps:
            flag("STATE_EVIDENCE_GAP", sid, gap)

    if not states:
        flag("EMPTY_STATES", "campaign", "No state ledger supplied.")
    if not _reviewed(data.get("comparison_review")):
        flag("COMPARISON_SCOPE_UNKNOWN", "campaign", "Bind constraints, references, accuracy and the intended claim across selected states.")
    references = data.get("references", {})
    seen_edges = set()
    for edge in data.get("edges", []):
        eid = edge.get("id")
        result = {"id": eid, "status": "requires_review"}
        before = len(findings)
        if not eid or eid in seen_edges:
            flag("EDGE_ID_INVALID", eid, "Edge IDs must be unique and nonempty.")
        seen_edges.add(eid)
        terms = edge.get("state_coefficients", {})
        if not terms:
            flag("MISSING_STATE_TERMS", eid, "Supply signed stoichiometric state coefficients.")
        static, vib = 0.0, 0.0
        for sid, coeff in terms.items():
            row = states.get(sid, {})
            state_result = next((item for item in state_results if item.get("id") == sid), None)
            if state_result is None:
                flag("STATE_NOT_DECLARED", eid, sid)
            elif state_result.get("status") != "evidence_linked":
                flag("STATE_NOT_ACCEPTED_FOR_EDGE", eid, sid)
            if not _finite(coeff) or coeff == 0 or not all(_finite(row.get(k)) for k in ("electronic_eV", "vib_eV")):
                flag("INVALID_ENERGY_TERM", eid, sid)
                continue
            if row.get("normalization") != "eV_per_selected_cell":
                flag("ENERGY_NORMALIZATION_UNKNOWN", eid, sid)
            static += coeff * row["electronic_eV"]
            vib += coeff * row["vib_eV"]
        ref_value = 0.0
        reference_coeffs = edge.get("reference_coefficients")
        if not isinstance(reference_coeffs, dict):
            flag("REFERENCE_TERMS_UNKNOWN", eid, "Supply reference_coefficients, including explicit {} when none.")
            reference_coeffs = {}
        for rid, coeff in reference_coeffs.items():
            ref = references.get(rid, {})
            if not _finite(coeff) or not _finite(ref.get("mu_eV")) or not ref.get("evidence_ids") or not ref.get("convention"):
                flag("REFERENCE_EVIDENCE_GAP", eid, rid)
            else:
                ref_value += coeff * ref["mu_eV"]
        balance = edge.get("balance_review", {})
        if not _reviewed(balance):
            flag("REACTION_BALANCE_UNKNOWN", eid, "Review full-cell atoms, charge and electron/proton reservoirs, including coadsorbates.")
        if not _reviewed(edge.get("other_corrections_review")) or not _finite(edge.get("other_eV")):
            flag("OTHER_CORRECTIONS_UNKNOWN", eid, "Declare other_eV, including reviewed zero; prevent double counting.")
        if len(findings) == before:
            total = static + vib + ref_value + edge["other_eV"]
            result.update({"status": "bookkeeping_complete", "components_eV": {"static": static, "vibrational": vib, "reference": ref_value, "other": edge["other_eV"]}, "delta_g_eV": total})
            reported = edge.get("reported_delta_g_eV")
            if reported is not None and (not _finite(reported) or abs(total - reported) > 1e-6):
                result["status"] = "requires_review"
                flag("REPORTED_TOTAL_MISMATCH", eid, "Total differs from explicit component ledger by more than 1e-6 eV (bookkeeping tolerance, not physical accuracy).")
        edge_results.append(result)
    if not edge_results:
        flag("EMPTY_EDGES", "campaign", "No reaction edges supplied.")
    # Algebraic cancellation is independent of whether numerical chemistry is validated.
    comparisons = []
    by_id = {e.get("id"): e for e in data.get("edges", []) if e.get("id")}
    for pair in data.get("edge_comparisons", []):
        left, right = by_id.get(pair.get("left")), by_id.get(pair.get("right"))
        if left is None or right is None or not all(isinstance(e.get("reference_coefficients"), dict) for e in (left, right)):
            flag("COMPARISON_EDGE_UNKNOWN", "campaign", str(pair))
            continue
        lrefs, rrefs = left["reference_coefficients"], right["reference_coefficients"]
        if not all(_finite(v) for v in [*lrefs.values(), *rrefs.values()]):
            flag("COMPARISON_COEFFICIENT_INVALID", "campaign", str(pair))
            continue
        net = {k: rrefs.get(k, 0) - lrefs.get(k, 0) for k in lrefs.keys() | rrefs.keys()}
        comparisons.append({**pair, "right_minus_left_reference_coefficients": {k: v for k, v in net.items() if v != 0}, "shared_references_cancel": not any(net.values())})
    return {"schema_version": "1", "status": "requires_review" if findings else "evidence_linked_bookkeeping",
            "states": state_results, "edges": edge_results, "edge_comparisons": comparisons,
            "findings": findings, "scientific_acceptance": "calling_model_review_required",
            "policy": "Checks links and arithmetic, not the truth of supplied reviews. Local updates never validate other states; no universal energy/imaginary-frequency cutoff or automatic recomputation."}
