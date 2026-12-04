"""Bounded bilingual task constraints; no external model or NLP runtime."""
from __future__ import annotations

import re
from typing import Any

TARGETS = {
    "committor_validation": ("committor", "承诺概率", "承诺函数", "分界面验证", "分界面检验", "打靶轨迹"),
    "infrequent_metadynamics_rates": ("infrequent metadynamics", "infrequent metad", "imetad", "低频元动力学", "稀疏元动力学", "元动力学速率"),
    "hamiltonian_ti_audit": ("hamiltonian ti", "hamiltonian thermodynamic integration", "tilambda", "scalee", "谐振参考", "谐波参考"),
    "input_audit": ("input audit", "input consistency", "incar", "poscar", "potcar", "输入检查", "文件配对"),
    "phonon": ("phonons", "phonon", "phonopy", "frequency", "frequencies", "vibrational frequency", "vibrational frequencies", "振动", "频率", "声子", "振动频率"),
    "neb": ("nudged elastic band", "neb"),
    "dimer": ("improved dimer", "dimer", "二聚体"),
    "hybrid": ("hybrid functional", "hybrid", "hse06", "hse", "pbe0", "混合泛函", "杂化泛函"),
    "magnetism": ("spin-orbit", "soc", "自旋轨道", "非共线"),
    "magnetic_anisotropy": ("magnetic anisotropy", "magnetocrystalline anisotropy", "磁晶各向异性", "磁各向异性", "mae"),
    "bands": ("band structure", "bands", "能带"),
    "dos": ("density of states", "dos", "态密度"),
    "relax_static": ("geometry optimization", "structural optimization", "relaxation", "relaxations", "relax", "结构优化", "几何优化", "弛豫"),
    "aimd": ("molecular dynamics", "aimd", "nvt", "nve", "npt", "nph", "msd", "mean squared displacement", "diffusion", "分子动力学", "均方位移", "扩散"),
    "mlff": ("mlff", "machine learning force field", "machine learning potential", "machine learned potential", "machine-learned potential", "机器学习势", "机器学习力场"),
    "advanced_md": ("enhanced sampling", "reaction coordinate", "collective variable", "增强采样", "反应坐标", "集体变量"),
    "surface": ("surface", "surfaces", "slab", "表面", "吸附"),
    "defect": ("defect", "defects", "charged defect", "charged defects", "缺陷", "带电缺陷"),
    "free_energy": ("free energy", "gibbs", "thermochemistry", "自由能", "热化学"),
    "gw": ("gw", "g0w0", "quasiparticle", "quasiparticles"),
    "bse": ("bse", "bethe-salpeter", "bethe salpeter", "激子"),
    "response": ("xas", "nmr", "核磁", "吸收谱"),
}


def _pattern(alias: str) -> str:
    return r"(?<![A-Za-z0-9_])" + re.escape(alias) + r"(?![A-Za-z0-9_])" if alias.isascii() else re.escape(alias)


def mentions(text: str) -> list[dict[str, Any]]:
    found = []
    for target, aliases in TARGETS.items():
        for alias in aliases:
            for match in re.finditer(_pattern(alias), text, re.IGNORECASE):
                found.append({"target": target, "start": match.start(), "end": match.end(), "text": match.group()})
    return sorted(found, key=lambda item: (item["start"], -(item["end"] - item["start"])))


def analyze_task(text: str) -> dict[str, Any]:
    """Preserve offsets and distinguish excluded actions from diagnostic symptoms.

    Only explicit action negations are masked. Ambiguous stage/combination
    constraints stay visible and prevent an automatic global interpretation.
    """
    constraints = []
    object_scopes = []
    ambiguities = []
    alternative_groups = []
    routing = list(text)
    # Do not split decimal version strings or file names at periods.
    clauses = list(re.finditer(r"(?:(?![.,\uff0c;\uff1b。\n!?\uff01\uff1f](?:\s|$)|[,\uff0c;\uff1b。\n!?\uff01\uff1f]).)+", text))
    negative = re.compile(
        r"\b(?:do\s+not|don't|never|skip|omit|exclude|without|no\s+need\s+(?:to|for))\b"
        r"|\bno\s+(?:new\s+)?(?:phonons?|neb|soc|dos|relaxation|gw|bse|g0w0)\b"
        r"|\bnot\s+(?:an?\s+)?(?:magnetic|magnetocrystalline)\s+anisotropy"
        r"|(?:暂时不|先不|不要|不用|无需|不需要|不做|不算|不计算|不重新计算|不重算|不想(?:再|重新)?|不准备|不打算|不计划|不是.*?各向异性)", re.IGNORECASE)
    contrast = re.compile(r"\b(?:but|instead|then|rather\s+than)\b|但是|但|而是|改用|随后|然后", re.IGNORECASE)
    conditional_scope = False
    previous_end = 0
    for clause_match in clauses:
        clause = clause_match.group()
        if re.search(r"[.;\uff1b。\n!?\uff01\uff1f]", text[previous_end:clause_match.start()]):
            conditional_scope = False
        previous_end = clause_match.end()
        # Conditional and double-negative clauses need model interpretation;
        # a local "do not" inside them is not an unconditional prohibition.
        complex_scope = re.search(r"\b(?:if|unless|provided that|only if)\b|如果|若|除非|只有|否则|并非不|不是不|不能不|不得不|\bnot\s+(?:required\s+)?to\s+not\b|\bdo\s+not\s+(?:skip|omit|exclude)\b", clause, re.IGNORECASE)
        conditional_scope = conditional_scope or bool(complex_scope)
        if conditional_scope:
            constraints.append({"action": "conditional_or_nested_scope", "text": clause.strip(),
                                "start": clause_match.start(), "end": clause_match.end(),
                                "scope": "requires_model_review"})
            ambiguities.append({"code": "MODEL_REVIEW_REQUIRED", "text": clause.strip(),
                                "reason": "condition or nested negation cannot be flattened into a global instruction"})
            continue
        if re.search(r"以前|之前|曾经|旧设置|\b(?:previously|formerly|old settings)\b", clause, re.IGNORECASE) and not re.search(r"现在|改为|改用|\b(?:now|instead)\b", clause, re.IGNORECASE):
            constraints.append({"action": "historical_context", "text": clause.strip(),
                                "start": clause_match.start(), "end": clause_match.end(), "scope": "not_current_configuration"})
            routing[clause_match.start():clause_match.end()] = " " * len(clause)
            continue
        # An explicit comparison is a branch request, not a global prohibition.
        comparison = bool(re.search(r"with\s+and\s+without|有无|\b(?:versus|vs)\b|\beither\b.*\bor\b|(?:选择|选用).*(?:或|还是)|(?:比较|对比|compare).*(?:与|和|\band\b|\bor\b|/)|(?:是否|需不需要|需不需|要不要)(?:需要|使用|开启)?", clause, re.IGNORECASE))
        if comparison:
            targets = sorted({m["target"] for m in mentions(clause)})
            alternative_groups.append({"text": clause.strip(), "targets": targets, "status": "alternatives_not_cumulative"})
            continue
        for neg in negative.finditer(clause):
            if re.match(r"(?:不要|不用|无需|不)(?:只|仅)|not\s+only\b", clause[neg.start():], re.IGNORECASE):
                continue
            if re.match(r"not\s+only\b", clause[neg.start():], re.IGNORECASE):
                continue
            end = contrast.search(clause, neg.end())
            scope_end = end.start() if end else len(clause)
            scope = clause[neg.start():scope_end]
            targets = mentions(scope)
            if not targets:
                assignments = list(re.finditer(r"\b([A-Za-z][A-Za-z0-9_]*)\s*=\s*([^\s,;\uff0c\uff1b]+)", scope))
                if assignments:
                    for assignment in assignments:
                        constraints.append({"action": "exclude_setting_value", "target": assignment.group(1).upper(), "value": assignment.group(2), "text": scope.strip(), "scope": "explicit_clause"})
                    start = clause_match.start() + neg.start()
                    stop = clause_match.start() + scope_end
                    routing[start:stop] = " " * (stop - start)
                    continue
                ambiguities.append({"code": "UNRESOLVED_NEGATION_SCOPE", "text": scope.strip()})
                continue
            unique = sorted({m["target"] for m in targets})
            role_matches = list(re.finditer(
                r"\b(?:substrate|adsorbate|surface\s+layers?|frozen\s+layers?|active\s+atoms?|environment|基底|吸附物|表面层|冻结层|活性原子|环境)\b",
                scope, re.IGNORECASE))
            if role_matches:
                roles = sorted({match.group().casefold() for match in role_matches})
                object_scopes.append({"action": "scoped_exclusion", "targets": unique, "object_roles": roles,
                                      "text": scope.strip(), "scope": "object_role"})
                constraints.append({"action": "scoped_exclusion", "targets": unique, "object_roles": roles,
                                    "text": scope.strip(), "scope": "object_role"})
                ambiguities.append({"code": "OBJECT_SCOPE_REQUIRES_BINDING", "text": scope.strip(),
                                    "targets": unique, "object_roles": roles,
                                    "reason": "object-specific restriction must not be flattened into a workflow-wide exclusion"})
                continue
            joined = bool(re.search(r"\band\b|\bor\b|以及|和|与|、", scope, re.IGNORECASE))
            deferred = bool(re.search(r"暂时|先不|for\s+now|yet|later", scope, re.IGNORECASE))
            stage_scoped = bool(re.search(r"\b(?:during|for|in\s+the)\b|阶段|过程中|用于|(?<!不)用.+(?:计算|算)", re.sub(r"for\s+now", "", scope, flags=re.IGNORECASE), re.IGNORECASE))
            if stage_scoped or (len(unique) > 1 and not joined):
                constraints.append({"action": "scoped_exclusion", "targets": unique, "text": scope.strip(), "scope": "stage_or_method_combination"})
                ambiguities.append({"code": "STAGE_SCOPE_REQUIRES_BINDING", "text": scope.strip(), "targets": unique})
                continue
            action = "defer" if deferred else "exclude_new_calculation"
            for target in unique:
                constraints.append({"action": action, "target": target, "text": scope.strip(), "scope": "explicit_clause"})
            start = clause_match.start() + neg.start()
            stop = clause_match.start() + scope_end
            routing[start:stop] = " " * (stop - start)
    # Explicitly supplied existing results can be analyzed without scheduling a new calculation.
    for clause_match in clauses:
        clause = clause_match.group()
        if re.search(r"已有|现有|已完成|已算好|existing|already\s+(?:computed|calculated)|provided\s+results", clause, re.IGNORECASE):
            targets = {m["target"] for m in mentions(clause)}
            # In phrases such as “不想重算声子,只想用已有结果…”, the
            # existing artifact is the object named by the preceding scoped
            # exclusion. Preserve that identity instead of attaching the
            # evidence only to the downstream free-energy objective.
            for item in object_scopes:
                if item.get("scope") == "object_role":
                    targets.update(item.get("targets", ()))
            for item in constraints:
                if item.get("action") in {"exclude_new_calculation", "defer", "scoped_exclusion"}:
                    target = item.get("target")
                    if target:
                        targets.add(target)
                    targets.update(item.get("targets", ()))
            flattened = set()
            for value in targets:
                flattened.update(value if isinstance(value, (set, list, tuple)) else (value,))
            for target in sorted(flattened):
                constraints.append({"action": "use_existing_evidence", "target": target, "text": clause.strip(), "scope": "evidence_only"})
    active_text = "".join(routing)
    for reference in re.finditer(r"沿用(?:上[述一]|前[述一])[^\uff0c,。;\uff1b\n]*|其余(?:设置|参数)?不变|前者|后者|上述方案|\b(?:same settings|as above|the former|the latter|previous stage)\b", active_text, re.IGNORECASE):
        ambiguities.append({"code": "REFERENCE_SCOPE_REQUIRES_BINDING", "reference_text": reference.group(),
                            "start": reference.start(), "end": reference.end(),
                            "text": "bind the referenced stage explicitly; do not copy the nearest settings implicitly"})
    assignments = {}
    for match in re.finditer(r"\b([A-Za-z][A-Za-z0-9_]*)\s*=\s*([^\s,;\uff0c\uff1b]+)", active_text):
        assignments.setdefault(match.group(1).upper(), set()).add(match.group(2).casefold())
    for tag, values in assignments.items():
        if len(values) > 1:
            ambiguities.append({"code": "SETTING_SCOPE_REQUIRES_BINDING", "tag": tag,
                                "values": sorted(values), "text": "multiple values may belong to different stages or revisions; do not select the first value"})
    ordering = []
    for match in re.finditer(r"(?:先|first\b)(.+?)(?:随后|然后|再|后|\bthen\b)(.+?)(?:[。;\uff1b!?\uff01\uff1f]|$)", active_text, re.IGNORECASE):
        before = sorted({m["target"] for m in mentions(match.group(1))})
        after = sorted({m["target"] for m in mentions(match.group(2))})
        if before and after:
            ordering.append({"before": before, "after": after, "text": match.group()})
    active_targets = {m["target"] for m in mentions(active_text)}
    excluded = {c["target"] for c in constraints if c["action"] == "exclude_new_calculation"}
    deferred = {c["target"] for c in constraints if c["action"] == "defer"}
    existing = {c["target"] for c in constraints if c["action"] == "use_existing_evidence"}
    for target in sorted(excluded & active_targets - existing):
        ambiguities.append({"code": "CONTRADICTORY_REQUEST", "target": target, "text": "explicit exclusion and positive mention coexist; bind their stages before planning"})
    # A negated clause is removed from the active routing text, but an
    # explicitly reused artifact must remain routable. Reintroduce only the
    # canonical target names, so “do not recompute phonons; use the existing
    # result for free energy” still retrieves both evidence pools without
    # turning the excluded calculation back into a new stage.
    if existing:
        active_text = (active_text + " " + " ".join(sorted(existing))).strip()
    return {"routing_text": active_text, "constraints": constraints, "object_scopes": object_scopes,
            "excluded_targets": sorted(excluded), "deferred_targets": sorted(deferred),
            "existing_evidence_targets": sorted(existing), "alternatives": alternative_groups,
            "ordering_constraints": ordering,
            "ambiguities": ambiguities, "scope": "explicit task-action constraints, not arbitrary natural-language understanding"}
