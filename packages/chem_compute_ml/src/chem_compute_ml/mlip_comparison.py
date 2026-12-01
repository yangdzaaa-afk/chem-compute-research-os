"""Compare relative energies and tie-aware ranks within explicitly declared candidate groups."""

from __future__ import annotations

import math

from chem_compute_core.runtime_support import JsonDict

from chem_compute_ml.mlip_model_selection import EVIDENCE_BOUNDARY


def mlip_compare_model_agreement(arguments: JsonDict) -> JsonDict:
    tie_tolerance = arguments.get("tie_tolerance_ev", 1e-6)
    top_k = arguments.get("top_k", 5)
    if (
        isinstance(tie_tolerance, bool)
        or not isinstance(tie_tolerance, int | float)
        or not math.isfinite(tie_tolerance)
        or not 0 <= tie_tolerance <= 1
    ):
        return {
            "status": "blocked",
            "blockers": ["tie_tolerance_ev_must_be_between_0_and_1"],
            "comparison_groups": [],
        }
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 128:
        return {
            "status": "blocked",
            "blockers": ["top_k_must_be_between_1_and_128"],
            "comparison_groups": [],
        }
    rows = [dict(row) for row in arguments.get("result_rows") or []]
    grouped: dict[str, dict[str, dict[str, JsonDict]]] = {}
    unassigned_rows: list[JsonDict] = []
    issues: list[JsonDict] = []
    conflicted_results: set[tuple[str, str, str]] = set()
    for index, row in enumerate(rows):
        group = str(row.get("comparison_group") or "").strip()
        candidate = str(
            row.get("candidate_id") or row.get("structure") or row.get("input_structure_hash") or ""
        ).strip()
        model = str(row.get("model") or "").strip()
        if not group:
            unassigned_rows.append(
                {
                    "row_index": index,
                    "candidate_id": candidate or None,
                    "reason": "comparison_group_missing",
                }
            )
            continue
        if not candidate or not model:
            issues.append(
                {
                    "row_index": index,
                    "comparison_group": group,
                    "reason": "candidate_id_or_model_missing",
                }
            )
            continue
        result_key = (group, candidate, model)
        if result_key in conflicted_results:
            continue
        energy = row.get("energy_ev")
        if (
            row.get("status") not in {"executed", "ok"}
            or isinstance(energy, bool)
            or not isinstance(energy, int | float)
            or not math.isfinite(energy)
        ):
            issues.append(
                {
                    "comparison_group": group,
                    "candidate_id": candidate,
                    "model": model,
                    "reason": "result_missing_valid_energy",
                }
            )
            continue
        candidate_rows = grouped.setdefault(group, {}).setdefault(candidate, {})
        if model in candidate_rows:
            if not math.isclose(
                float(candidate_rows[model]["energy_ev"]), float(energy), abs_tol=1e-12
            ):
                issues.append(
                    {
                        "comparison_group": group,
                        "candidate_id": candidate,
                        "model": model,
                        "reason": "conflicting_duplicate_model_result",
                    }
                )
                del candidate_rows[model]
                conflicted_results.add(result_key)
            continue
        candidate_rows[model] = {
            "energy_ev": float(energy),
            "weight_ref": row.get("model_ref") or row.get("weight_ref"),
        }

    comparisons: list[JsonDict] = []
    for group, candidates in sorted(grouped.items()):
        models = sorted({model for result in candidates.values() for model in result})
        if len(candidates) < 2:
            issues.append({"comparison_group": group, "reason": "fewer_than_two_candidates"})
            continue
        model_results: dict[str, dict[str, JsonDict]] = {}
        top_k_union: dict[str, list[str]] = {}
        for model in models:
            available = {
                candidate: candidate_results[model]
                for candidate, candidate_results in candidates.items()
                if model in candidate_results
            }
            if not available:
                continue
            baseline = min(item["energy_ev"] for item in available.values())
            relative = {
                candidate: item["energy_ev"] - baseline for candidate, item in available.items()
            }
            ranks = _tie_aware_ranks(relative, float(tie_tolerance))
            count = len(available)
            model_results[model] = {}
            for candidate in available:
                rank = ranks[candidate]["rank"]
                normalized = (rank - 1.0) / (count - 1) if count > 1 else 0.0
                model_results[model][candidate] = {
                    "energy_ev": available[candidate]["energy_ev"],
                    "relative_energy_ev": relative[candidate],
                    "rank": rank,
                    "rank_min": ranks[candidate]["rank_min"],
                    "rank_max": ranks[candidate]["rank_max"],
                    "is_tied": ranks[candidate]["rank_min"] != ranks[candidate]["rank_max"],
                    "normalized_rank": normalized,
                    "weight_ref": available[candidate]["weight_ref"],
                }
            top_k_union[model] = sorted(
                candidate
                for candidate, values in model_results[model].items()
                if values["rank_min"] <= top_k
            )
        candidate_ids = sorted(candidates)
        consensus_values: dict[str, float] = {}
        candidate_summaries: list[JsonDict] = []
        for candidate in candidate_ids:
            rows_by_model = {
                model: model_results[model][candidate]
                for model in model_results
                if candidate in model_results[model]
            }
            normalized_ranks = [item["normalized_rank"] for item in rows_by_model.values()]
            consensus_values[candidate] = sum(normalized_ranks) / len(normalized_ranks)
            actual_ranks = [item["rank"] for item in rows_by_model.values()]
            candidate_summaries.append(
                {
                    "candidate_id": candidate,
                    "models": rows_by_model,
                    "model_count": len(rows_by_model),
                    "missing_models": sorted(set(models) - set(rows_by_model)),
                    "consensus_mean_normalized_rank": consensus_values[candidate],
                    "model_rank_span": max(actual_ranks) - min(actual_ranks)
                    if actual_ranks
                    else None,
                }
            )
        consensus_rank_data = _tie_aware_ranks(consensus_values, 1e-12)
        for row in candidate_summaries:
            rank_data = consensus_rank_data[row["candidate_id"]]
            row["consensus_rank"] = rank_data["rank"]
            row["consensus_rank_min"] = rank_data["rank_min"]
            row["consensus_rank_max"] = rank_data["rank_max"]
        consensus_top_k = sorted(
            candidate
            for candidate, values in consensus_rank_data.items()
            if values["rank_min"] <= top_k
        )
        comparisons.append(
            {
                "comparison_group": group,
                "candidate_count": len(candidate_ids),
                "expected_models": models,
                "model_comparisons": {
                    model: {
                        "candidate_count": len(model_results[model]),
                        "missing_candidates": sorted(
                            set(candidate_ids) - set(model_results[model])
                        ),
                        "ranking": model_results[model],
                        "top_k_candidate_ids_including_boundary_ties": top_k_union[model],
                    }
                    for model in model_results
                },
                "consensus_top_k_candidate_ids_including_boundary_ties": consensus_top_k,
                "top_k": top_k,
                "candidates": candidate_summaries,
            }
        )
    return {
        "status": "ok"
        if comparisons and not unassigned_rows and not issues
        else "partial"
        if comparisons
        else "blocked",
        "comparison_group_count": len(comparisons),
        "comparisons": comparisons,
        "unassigned_rows": unassigned_rows,
        "issues": issues,
        "ranking_basis": "per-model relative energies within explicit comparison_group; absolute cross-model energy offsets are never compared",
        "tie_tolerance_ev": float(tie_tolerance),
        "top_k": top_k,
        "evidence_boundary": EVIDENCE_BOUNDARY,
        "can_promote_to_success": False,
    }


def _tie_aware_ranks(values: dict[str, float], tolerance: float) -> dict[str, JsonDict]:
    ordered = sorted(values.items(), key=lambda item: (item[1], item[0]))
    result: dict[str, JsonDict] = {}
    index = 0
    while index < len(ordered):
        start = index
        anchor = ordered[index][1]
        while index + 1 < len(ordered) and ordered[index + 1][1] - anchor <= tolerance:
            index += 1
        end = index
        rank_min = float(start + 1)
        rank_max = float(end + 1)
        rank = (rank_min + rank_max) / 2
        for candidate, _ in ordered[start : end + 1]:
            result[candidate] = {"rank": rank, "rank_min": rank_min, "rank_max": rank_max}
        index += 1
    return result
