"""Validate a calling model's stage interpretation; never invoke another model."""
from __future__ import annotations

from .conflicts import compatibility_review
from .graph import dependency_layers
from .predicates import normalize_settings
from .semantics import analyze_task, mentions
from .stages import resolve_stage_settings


def review_interpretation(task: str, interpretation: dict) -> dict:
    """Check traceability and stage-local compatibility of a model-proposed IR.

    Coverage means original text was addressed, not that the interpretation is
    scientifically correct. Conditional branches remain gated until evidence is
    provided through the scientific plan, not through a model's assertion.
    """
    errors, pending, findings, stages, spans = [], [], [], [], []
    if not isinstance(interpretation, dict):
        return {"status": "invalid", "errors": ["interpretation must be an object"]}
    raw_stages = interpretation.get("stages", [])
    if not isinstance(raw_stages, list) or not raw_stages:
        return {"status": "invalid", "errors": ["stages must be a nonempty list"]}
    resolved, inheritance_errors = resolve_stage_settings(raw_stages)
    errors.extend(inheritance_errors)
    raw_ids = {s["id"] for s in raw_stages if isinstance(s, dict) and isinstance(s.get("id"), str)}
    ids = set()
    for index, stage in enumerate(raw_stages):
        if not isinstance(stage, dict) or not isinstance(stage.get("id"), str) or not stage["id"]:
            errors.append(f"stage {index}: nonempty string id required")
            continue
        if stage["id"] in ids:
            errors.append("duplicate stage: " + stage["id"])
        ids.add(stage["id"])
        action = stage.get("action")
        if action not in {"calculate", "analyze_existing", "exclude", "defer", "historical", "compare", "decide"}:
            errors.append(stage["id"] + ": invalid action")
        quote = stage.get("source_span", {})
        start, end = (quote.get("start"), quote.get("end")) if isinstance(quote, dict) else (None, None)
        if not (type(start) is int and type(end) is int and 0 <= start < end <= len(task)):
            errors.append(stage["id"] + ": invalid original source span")
            original = ""
        else:
            original = task[start:end]
            spans.append((start, end))
            if quote.get("text") != original:
                errors.append(stage["id"] + ": source quotation differs from original task")
        settings = stage.get("settings", {})
        if not isinstance(settings, dict):
            errors.append(stage["id"] + ": settings must be an object")
            settings = {}
        text = stage.get("objective", "")
        if not isinstance(text, str) or not text.strip():
            errors.append(stage["id"] + ": objective required")
            text = ""
        dependencies = stage.get("depends_on", [])
        if not isinstance(dependencies, list) or not all(isinstance(key, str) for key in dependencies):
            errors.append(stage["id"] + ": depends_on must be string IDs")
            dependencies = []
        condition = stage.get("condition")
        if condition:
            pending.append({"stage": stage["id"], "code": "CONDITION_REQUIRES_EVIDENCE", "condition": condition})
        local = analyze_task(original)
        bindings = stage.get("reference_bindings", [])
        bound_phrases = set()
        if not isinstance(bindings, list):
            errors.append(stage["id"] + ": reference_bindings must be a list")
            bindings = []
        for binding in bindings:
            if not isinstance(binding, dict):
                errors.append(stage["id"] + ": reference binding must be an object")
                continue
            phrase, target, role = binding.get("phrase"), binding.get("stage_id"), binding.get("role")
            valid = isinstance(phrase, str) and bool(phrase) and phrase in original and isinstance(target, str) and target in raw_ids and target != stage["id"]
            if role == "settings":
                valid = valid and stage.get("inherit_from") == target
            elif role == "artifact":
                reuse = stage.get("reuse_from", [])
                valid = valid and isinstance(reuse, list) and target in reuse
            elif role != "comparison":
                valid = False
            if not valid:
                errors.append(stage["id"] + ": reference binding lacks a quoted phrase, valid target or matching inheritance/reuse")
            else:
                bound_phrases.add(phrase)
        for ambiguity in local["ambiguities"]:
            if ambiguity.get("code") == "REFERENCE_SCOPE_REQUIRES_BINDING" and ambiguity.get("reference_text") in bound_phrases:
                continue
            pending.append({"stage": stage["id"], "code": "SOURCE_SCOPE_REVIEW", "detail": ambiguity})
        resolved_record = resolved.get(stage["id"], {})
        normalized = resolved_record.get("effective_settings", {})
        for constraint in local["constraints"]:
            if constraint["action"] == "exclude_setting_value":
                tag = constraint["target"]
                forbidden = normalize_settings({tag: constraint["value"]})[tag]
                if tag in normalized and normalized[tag] == forbidden:
                    pending.append({"stage": stage["id"], "code": "FORBIDDEN_SETTING_PROPOSED", "tag": tag, "value": forbidden})
        if action == "calculate" and local["excluded_targets"]:
            pending.append({"stage": stage["id"], "code": "NEGATION_INTERPRETATION_REVIEW", "constraints": local["constraints"]})
        if action == "calculate" and any(c["action"] == "historical_context" for c in local["constraints"]):
            pending.append({"stage": stage["id"], "code": "HISTORICAL_SETTING_REUSED"})
        context = stage.get("scientific_context", {})
        if not isinstance(context, dict):
            errors.append(stage["id"] + ": scientific_context must be an object")
            context = {}
        for field, allowed in (("electronic_character", ("metal", "insulator")), ("cell_shape", ("cubic", "noncubic"))):
            if field in context and context[field] not in allowed:
                errors.append(stage["id"] + ": invalid scientific_context." + field)
        if "charge" in context and type(context["charge"]) not in (int, float):
            errors.append(stage["id"] + ": scientific_context.charge must be numeric")
        if action in {"calculate", "analyze_existing", "compare", "decide"}:
            source_targets = {m["target"] for m in mentions(local["routing_text"])}
            declared_targets = {m["target"] for m in mentions(text)}
            # A named source method cannot disappear just because the model
            # paraphrased its stage objective. This flags, rather than repairs, it.
            missing_targets = sorted(source_targets - declared_targets)
            if missing_targets:
                pending.append({"stage": stage["id"], "code": "SOURCE_TARGET_NOT_REPRESENTED", "targets": missing_targets})
            compatibility = compatibility_review(text, analyze_task(text), normalized, context=context)
            for finding in compatibility["findings"]:
                findings.append({**finding, "stage_id": stage["id"]})
            for gap in compatibility["context_gaps"]:
                pending.append({"stage": stage["id"], "code": "SCIENTIFIC_CONTEXT_REQUIRED", **gap})
            if compatibility["specialized_selectors_requiring_review"]:
                pending.append({"stage": stage["id"], "code": "SPECIALIZED_METHOD_REVIEW", "tags": compatibility["specialized_selectors_requiring_review"]})
            resolved_record["compatibility_review"] = compatibility
        stages.append({**stage, "settings": normalized, "depends_on": dependencies, **resolved_record})
    layers, graph_errors = dependency_layers(stages)
    errors.extend(graph_errors)
    for index, char in enumerate(task):
        if char.isalnum() and not any(start <= index < end for start, end in spans):
            errors.append("uncovered original text begins at offset " + str(index))
            break
    unresolved = interpretation.get("unresolved", [])
    if not isinstance(unresolved, list):
        errors.append("unresolved must be a list")
        unresolved = []
    for item in unresolved:
        pending.append({"code": "MODEL_REPORTED_UNRESOLVED", "detail": item})
    # Detect reuse across declared model changes without claiming every change is invalid.
    by_id = {stage["id"]: stage for stage in stages}
    invariant_tags = ("GGA", "METAGGA", "LHFCALC", "LDAU", "LDAUU", "LSORBIT", "NELECT")
    for stage in stages:
        reuse = stage.get("reuse_from", [])
        if not isinstance(reuse, list) or not all(isinstance(key, str) for key in reuse):
            errors.append(stage["id"] + ": reuse_from must be string IDs")
            continue
        for key in reuse:
            source = by_id.get(key)
            if source is None or key not in stage["depends_on"]:
                errors.append(stage["id"] + ": reuse source must exist and be a direct dependency: " + key)
                continue
            if source.get("action") in {"exclude", "defer", "historical"}:
                errors.append(stage["id"] + ": inactive/history stage is not a validated artifact producer: " + key)
            if source.get("branch") and stage.get("branch") and source["branch"] != stage["branch"]:
                pending.append({"stage": stage["id"], "source_stage": key, "code": "CROSS_BRANCH_REUSE_REVIEW"})
            changed = [tag for tag in invariant_tags if tag in source["settings"] and tag in stage["settings"] and source["settings"][tag] != stage["settings"][tag]]
            pending.append({"stage": stage["id"], "source_stage": key, "code": "REUSE_PROVENANCE_REVIEW", "changed_declared_tags": changed,
                            "reason": "restart requires artifact-specific provenance and method validation; model declarations alone are insufficient"})
    return {"status": "invalid" if errors else ("requires_review" if pending or findings else "structurally_checked"),
            "errors": errors, "pending": pending, "method_conflicts": findings,
            "stages": stages, "dependency_layers": layers,
            "scope": "model interpretation traceability and stage-local checks, not semantic or scientific certification; no model invoked"}
