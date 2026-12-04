"""Evidence-linked method conflicts with explicit context and uncertainty."""
from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path
from typing import Any

from .incar import as_int, parse_value, truthy
from .predicates import evaluate, normalize_settings


def declared_settings(active: str, settings: dict | None = None) -> dict:
    values = normalize_settings(settings)
    for match in re.finditer(r"\b([A-Za-z][A-Za-z0-9_]*)\s*=\s*([^\s,;\uff0c\uff1b]+)", active):
        if match.group(1).upper() not in values:
            with contextlib.suppress(ValueError):
                values[match.group(1).upper()] = parse_value(match.group(2).rstrip("。!?\uff01\uff1f)"))
    return values


def method_conflicts(text: str, semantics: dict, settings: dict | None = None, *, context: dict | None = None) -> list[dict[str, Any]]:
    active = semantics.get("routing_text", text).casefold()
    values = declared_settings(active, settings)
    context = context or {}

    def contains(pattern: str) -> bool:
        return re.search(pattern, active, re.IGNORECASE) is not None

    facts = {
        "partial_hessian_context": context.get("finite_difference_subspace") == "partial",
        "hybrid": truthy(values.get("LHFCALC")) or contains(r"\b(?:hse(?:06)?|pbe0|hybrid)\b|杂化泛函|混合泛函"),
        "icharg_11": as_int(values.get("ICHARG")) == 11,
        "dos": contains(r"\bdos\b|density of states|态密度"),
        "line_path": contains(r"line[- ]mode|band[- ]path|高对称.*路径|线模式"),
        "bulk_efnv": contains(r"\be-?fnv\b|kumagai|freysoldt"),
        "nonbulk": contains(r"\b(?:slab|monolayer|2d|molecule)\b|二维|薄膜|带电分子"),
        "fast_mlff": truthy(values.get("ML_LFAST")) or contains(r"fast (?:mlff|prediction|mode)|快速预测|快速.*mlff"),
        "bayesian": contains(r"bayesian|贝叶斯"),
        "dimer": as_int(values.get("IBRION")) == 44 or contains(r"\bdimer\b|二聚体"),
        "cell_relaxation": (as_int(values.get("ISIF"), 0) or 0) > 2 or contains(r"(?:relax|optimi[sz]).*(?:lattice|cell)|晶格优化|晶胞优化"),
        "vtst_optimizer": "IOPT" in values or contains(r"vtst.*optimi[sz]er"),
        "stock_build": contains(r"\bstock\b|unpatched|未打补丁|原版vasp|原版 vasp"),
        "harmonic_free_energy": contains(r"free energy|自由能|qha|准谐") and contains(r"harmonic|qha|谐|振动"),
        "imaginary_modes": contains(r"imaginary|虚频|不稳定模") and not contains(r"no imaginary|without imaginary|没有虚频|无虚频"),
        "empirical_dispersion": (as_int(values.get("IVDW"), 0) or 0) != 0 or contains(r"dft[- ]?d[34]|\bd[34]\b"),
        "nonlocal_dispersion": truthy(values.get("LUSE_VDW")) or contains(r"nonlocal.*vdw|non-local.*vdw|非局域.*范德华"),
        "ldau": truthy(values.get("LDAU")) or contains(r"dft\s*\+\s*u"),
        "lepsilon": truthy(values.get("LEPSILON")),
        "loptics": truthy(values.get("LOPTICS")),
        "noncollinear": truthy(values.get("LNONCOLLINEAR")) or truthy(values.get("LSORBIT")),
        "ispin_2": as_int(values.get("ISPIN")) == 2,
        "magmom": "MAGMOM" in values,
        "mbj": str(values.get("METAGGA", "")).upper() in {"MBJ", "LMBJ"} or contains(r"\bl?mbj\b"),
        "variational_target": ((as_int(values.get("NSW"), 0) or 0) > 0 and as_int(values.get("IBRION"), -1) in {0, 1, 2, 3, 5, 6, 7, 8, 44}) or contains(r"relaxation|geometry optimi[sz]ation|total energ|formation energ|phonon|forces|结构优化|弛豫|总能|形成能|声子|受力"),
        "metagga": "METAGGA" in values and str(values["METAGGA"]).upper() not in {"NONE", "--"},
        "lpead": truthy(values.get("LPEAD")),
        "metal": context.get("electronic_character") == "metal",
        "insulator": context.get("electronic_character") == "insulator",
        "methfessel_paxton": (as_int(values.get("ISMEAR"), 0) or 0) > 0,
        "ldipol": truthy(values.get("LDIPOL")),
        "charged": type(context.get("charge")) in (int, float) and context["charge"] != 0,
        "noncubic": context.get("cell_shape") == "noncubic",
    }
    path = Path(__file__).resolve().parents[2] / "references/workflows/method-conflicts.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    # A comparison elsewhere must not downgrade an unrelated combined configuration.
    alternative_conflicts = set()
    if not settings and not context:
        outside_comparisons = active
        for group in semantics.get("alternatives", []):
            comparison_text = group.get("text", "")
            if comparison_text:
                outside_comparisons = outside_comparisons.replace(comparison_text.casefold(), " ", 1)
            alternative_conflicts.update(
                finding["id"] for finding in method_conflicts(
                    comparison_text, {"routing_text": comparison_text})
            )
        if alternative_conflicts:
            alternative_conflicts.difference_update(
                finding["id"] for finding in method_conflicts(
                    outside_comparisons, {"routing_text": outside_comparisons})
            )
    conflicts = []
    for rule in rules:
        if all(facts.get(fact, False) for fact in rule["requires_all"]):
            checks = [evaluate(condition, values) for condition in rule.get("checks", [])]
            if False in checks:
                continue
            missing = [condition["tag"] for condition, result in zip(rule.get("checks", []), checks, strict=True) if result is None]
            conflicts.append({**rule, "status": "alternative_branch_review" if rule["id"] in alternative_conflicts else "requires_resolution",
                              "basis": "structured_settings_and_task" if settings else "task_mentions_require_scope_check",
                              "matched_facts": rule["requires_all"], "missing_context": missing,
                              "evaluation": "needs_context" if missing else "matched",
                              "blocks_combined_configuration": True,
                              "does_not_block": "explaining, comparing, or diagnosing the methods"})
    return conflicts


def compatibility_review(text: str, semantics: dict, settings: dict | None = None, *, context: dict | None = None) -> dict:
    """Report narrow coverage and missing physical context, never certify compatibility."""
    values, context = declared_settings(semantics.get("routing_text", text), settings), context or {}
    gaps = []
    if as_int(values.get("IBRION")) in {5, 6} and context.get("finite_difference_subspace") not in {"partial", "full"}:
        gaps.append({"field": "finite_difference_subspace", "reason": "Full versus partial Hessian changes supported displacement/mask handling and mode-count interpretation", "source": "https://vasp.at/wiki/Phonons_from_finite_differences"})
    if (truthy(values.get("LPEAD")) or (as_int(values.get("ISMEAR"), 0) or 0) > 0) and context.get("electronic_character") not in ("metal", "insulator"):
        gaps.append({"field": "electronic_character", "reason": "PEAD/smearing adequacy depends on actual metallic or insulating character", "source": "https://vasp.at/wiki/LPEAD" if truthy(values.get("LPEAD")) else "https://vasp.at/wiki/ISMEAR"})
    if truthy(values.get("LDIPOL")):
        if type(context.get("charge")) not in (int, float):
            gaps.append({"field": "charge", "reason": "NELECT alone does not establish net charge", "source": "https://vasp.at/wiki/LDIPOL"})
        elif context["charge"] != 0 and context.get("cell_shape") not in ("cubic", "noncubic"):
            gaps.append({"field": "cell_shape", "reason": "charged LDIPOL support depends on actual supercell geometry", "source": "https://vasp.at/wiki/LDIPOL"})
        if "IDIPOL" not in values:
            gaps.append({"field": "IDIPOL", "reason": "LDIPOL requires an explicit correction direction", "source": "https://vasp.at/wiki/LDIPOL"})
    # These selectors require specialized evidence not represented by a full
    # compatibility model here. Their presence cannot yield a clean certificate.
    unmodeled = sorted(tag for tag in {"XC", "LIBXC1", "LIBXC2", "EFIELD_PEAD", "LCALCEPS", "LCALCPOL", "ML_MODE", "I_CONSTRAINED_M", "FERWE", "FERDO"}
                       if tag in values and values[tag] is not False and values[tag] is not None and values[tag] != 0)
    reviews = context.get("method_reviews", {})
    if not isinstance(reviews, dict):
        reviews = {}
    reviewed = {}
    for tag in unmodeled:
        record = reviews.get(tag, {})
        if isinstance(record, dict) and record.get("status") == "validated_external" and record.get("evidence_ids") and record.get("provenance") and record.get("settings") == values:
            reviewed[tag] = record
    unmodeled = [tag for tag in unmodeled if tag not in reviewed]
    return {"findings": method_conflicts(text, semantics, settings, context=context),
            "context_gaps": gaps, "specialized_selectors_requiring_review": unmodeled,
            "external_method_reviews": reviewed,
            "compatibility_certified": False,
            "scope": "registered conditional checks only; context declarations require returned evidence; missing findings do not prove compatibility"}
