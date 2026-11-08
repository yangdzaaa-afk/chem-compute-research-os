import unittest

from vasp_brain.conflicts import compatibility_review, method_conflicts
from vasp_brain.planner import assess_plan_readiness, build_workflow_plan
from vasp_brain.review import review_interpretation
from vasp_brain.semantics import analyze_task
from vasp_brain.stages import resolve_stage_settings


def stage(task, key, **kwargs):
    return {"id": key, "objective": task, "action": "calculate", "settings": {},
            "source_span": {"start": 0, "end": len(task), "text": task}, "depends_on": [], **kwargs}


class StageContextTests(unittest.TestCase):
    def test_inherited_conflict_and_explicit_override(self):
        task = "HSE bands"
        stages = [stage(task, "base", settings={"LHFCALC": True, "ICHARG": 11}),
                  stage(task, "next", inherit_from="base", depends_on=["base"])]
        r = review_interpretation(task, {"stages": stages})
        self.assertIn("next", {f["stage_id"] for f in r["method_conflicts"]})
        stages[1]["settings"] = {"icharg": "2"}
        r = review_interpretation(task, {"stages": stages})
        self.assertNotIn("next", {f["stage_id"] for f in r["method_conflicts"]})
        result = r["stages"][1]
        self.assertEqual(result["setting_origins"]["LHFCALC"], "base")
        self.assertEqual(result["setting_overrides"]["ICHARG"], {"before": 11, "after": 2})

    def test_inheritance_never_assumed_from_dependency(self):
        r, errors = resolve_stage_settings([{"id": "a", "settings": {"ICHARG": 11}},
                                           {"id": "b", "depends_on": ["a"], "settings": {"LHFCALC": True}}])
        self.assertEqual(errors, [])
        self.assertNotIn("ICHARG", r["b"]["effective_settings"])

    def test_bad_inheritance_and_branch_leaks(self):
        task = "HSE bands"
        pairs = [
            [stage(task, "a", inherit_from="missing")],
            [stage(task, "a", inherit_from="b"), stage(task, "b", inherit_from="a")],
            [stage(task, "a"), stage(task, "b", inherit_from="a")],
            [stage(task, "a", action="historical"), stage(task, "b", inherit_from="a", depends_on=["a"])],
            [stage(task, "a", branch="PBE"), stage(task, "b", branch="HSE", inherit_from="a", depends_on=["a"])],
            [stage(task, "a", inherit_from=[])],
        ]
        for stages in pairs:
            with self.subTest(stages=stages):
                self.assertEqual(review_interpretation(task, {"stages": stages})["status"], "invalid")

    def test_reference_requires_real_binding(self):
        task = "Use the same settings for HSE bands"
        self.assertIn("REFERENCE_SCOPE_REQUIRES_BINDING", {a["code"] for a in analyze_task(task)["ambiguities"]})
        stages = [stage(task, "a"), stage(task, "b", inherit_from="a", depends_on=["a"],
                 reference_bindings=[{"phrase": "same settings", "stage_id": "a", "role": "settings"}])]
        result = review_interpretation(task, {"stages": stages})
        self.assertFalse(any(p.get("stage") == "b" and p["code"] == "SOURCE_SCOPE_REVIEW" for p in result["pending"]))
        stages[1]["reference_bindings"][0]["stage_id"] = "missing"
        self.assertEqual(review_interpretation(task, {"stages": stages})["status"], "invalid")

    def test_additional_physical_conflicts_and_controls(self):
        cases = [
            ({"METAGGA": "MBJ", "NSW": 40, "IBRION": 2}, {}, "MBJ_VARIATIONAL_TARGET"),
            ({"METAGGA": "R2SCAN", "LASPH": False}, {}, "METAGGA_ASPHERICAL_TERMS"),
            ({"LPEAD": True}, {"electronic_character": "metal"}, "METALLIC_PEAD"),
            ({"ISMEAR": 1}, {"electronic_character": "insulator"}, "INSULATOR_METHFESSEL_PAXTON"),
            ({"LDIPOL": True}, {"charge": 1, "cell_shape": "noncubic"}, "CHARGED_LDIPOL_NONCUBIC"),
        ]
        for settings, context, expected in cases:
            with self.subTest(expected=expected):
                self.assertIn(expected, {f["id"] for f in method_conflicts("electronic calculation", analyze_task("electronic calculation"), settings, context=context)})
        controls = [({"LPEAD": True}, {"electronic_character": "insulator"}, "METALLIC_PEAD"),
                    ({"ISMEAR": 1}, {"electronic_character": "metal"}, "INSULATOR_METHFESSEL_PAXTON"),
                    ({"LDIPOL": True}, {"charge": 0, "cell_shape": "noncubic"}, "CHARGED_LDIPOL_NONCUBIC"),
                    ({"METAGGA": "MBJ", "NSW": 0, "IBRION": -1}, {}, "MBJ_VARIATIONAL_TARGET")]
        for settings, context, absent in controls:
            self.assertNotIn(absent, {f["id"] for f in method_conflicts("band gap", analyze_task("band gap"), settings, context=context)})

    def test_missing_physical_context_not_certified(self):
        r = compatibility_review("response", analyze_task("response"), {"LPEAD": True})
        self.assertEqual(r["findings"], [])
        self.assertEqual(r["context_gaps"][0]["field"], "electronic_character")
        self.assertFalse(r["compatibility_certified"])
        r = compatibility_review("slab", analyze_task("slab"), {"LDIPOL": True, "NELECT": 100})
        self.assertIn("charge", {g["field"] for g in r["context_gaps"]})
        r = compatibility_review("response", analyze_task("response"), {"LCALCPOL": False, "XC": "PBE"})
        self.assertEqual(r["specialized_selectors_requiring_review"], ["XC"])
        settings = {"XC": "PBE"}
        record = {"status": "validated_external", "evidence_ids": ["actual-build-doc"], "provenance": {"build": "documented"}, "settings": settings}
        r = compatibility_review("response", analyze_task("response"), settings, context={"method_reviews": {"XC": record}})
        self.assertEqual(r["specialized_selectors_requiring_review"], [])
        self.assertIn("XC", r["external_method_reviews"])
        r = compatibility_review("response", analyze_task("response"), {"XC": "SCAN"}, context={"method_reviews": {"XC": record}})
        self.assertEqual(r["specialized_selectors_requiring_review"], ["XC"])

    def test_planner_exposes_and_gates_context_gaps(self):
        plan = build_workflow_plan("optical response", settings={"LPEAD": True})
        self.assertEqual(assess_plan_readiness(plan)["states"]["decision:compatibility_context"], "needs_method_choice")
        plan = build_workflow_plan("optical response", settings={"LPEAD": True}, scientific_context={"electronic_character": "metal"})
        self.assertIn("METALLIC_PEAD", {f["id"] for f in plan["method_conflicts"]})

    def test_source_method_cannot_disappear_in_paraphrase(self):
        task = "HSE DOS ICHARG=11"
        r = review_interpretation(task, {"stages": [stage(task, "a", objective="PBE DOS", settings={"ICHARG": 11})]})
        p = next(p for p in r["pending"] if p["code"] == "SOURCE_TARGET_NOT_REPRESENTED")
        self.assertIn("hybrid", p["targets"])

    def test_context_and_reference_invalid_shapes(self):
        task = "HSE DOS"
        for change in ({"scientific_context": []}, {"reference_bindings": None},
                       {"scientific_context": {"electronic_character": []}, "settings": {"LPEAD": True}},
                       {"scientific_context": {"charge": "unknown"}, "settings": {"LDIPOL": True}},
                       {"reference_bindings": [None]}, {"settings": {"MAGMOM": "100001*1"}}):
            self.assertEqual(review_interpretation(task, {"stages": [stage(task, "a", **change)]})["status"], "invalid")


if __name__ == "__main__":
    unittest.main()
