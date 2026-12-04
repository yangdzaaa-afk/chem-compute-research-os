import unittest

from vasp_brain.conflicts import method_conflicts
from vasp_brain.review import review_interpretation
from vasp_brain.semantics import analyze_task


def stage(task, **updates):
    return {"id": "s1", "objective": task, "action": "calculate", "settings": {},
            "source_span": {"start": 0, "end": len(task), "text": task}, "depends_on": [], **updates}


class ComplexReviewTests(unittest.TestCase):
    def test_conditions_are_not_global_exclusions(self):
        for text in ("如果出现虚频\uff0c则不要计算自由能", "Unless the modes are stable, do not calculate free energy", "不是不做声子", "Do not skip phonons"):
            with self.subTest(text=text):
                semantics = analyze_task(text)
                self.assertEqual(semantics["excluded_targets"], [])
                self.assertIn("MODEL_REVIEW_REQUIRED", {a["code"] for a in semantics["ambiguities"]})

    def test_historical_settings_and_multiple_values(self):
        result = analyze_task("以前使用 HSE ICHARG=11\uff1b现在做 PBE DOS ICHARG=2")
        self.assertNotIn("HSE", result["routing_text"])
        result = analyze_task("弛豫 LSORBIT=.FALSE.\uff1b能带 LSORBIT=.TRUE.")
        self.assertIn("SETTING_SCOPE_REQUIRES_BINDING", {a["code"] for a in result["ambiguities"]})

    def test_new_rules_have_typed_three_valued_conditions(self):
        def ids(settings):
            return {f["id"]: f for f in method_conflicts("DFT+U bands", analyze_task("DFT+U bands"), settings)}
        low = ids({"LDAU": "T", "ICHARG": "11", "LDAUL": [2, -1], "LMAXMIX": 2})
        self.assertIn("DFTU_D_FIXED_DENSITY_LMAXMIX", low)
        self.assertNotIn("DFTU_F_FIXED_DENSITY_LMAXMIX", low)
        self.assertNotIn("DFTU_D_FIXED_DENSITY_LMAXMIX", ids({"LDAU": True, "ICHARG": 11, "LDAUL": 2, "LMAXMIX": 4}))
        unknown = ids({"LDAU": True, "ICHARG": 11})
        self.assertEqual(unknown["DFTU_D_FIXED_DENSITY_LMAXMIX"]["evaluation"], "needs_context")
        self.assertTrue(unknown["DFTU_D_FIXED_DENSITY_LMAXMIX"]["missing_context"])
        self.assertIn("DFTU_F_FIXED_DENSITY_LMAXMIX", ids({"LDAU": True, "ICHARG": 11, "LDAUL": 3, "LMAXMIX": 4}))

    def test_response_and_version_rules(self):
        cases = [({"LHFCALC": True, "LEPSILON": True}, "HYBRID_DFPT_DIELECTRIC"),
                 ({"LEPSILON": True, "LOPTICS": True}, "COMBINED_DFPT_SUM_OVER_STATES"),
                 ({"LSORBIT": True, "ISPIN": 2, "MAGMOM": [1, 0, 0]}, "NONCOLLINEAR_ISPIN_MAGMOM_BUILD")]
        for settings, expected in cases:
            self.assertIn(expected, {f["id"] for f in method_conflicts("response", analyze_task("response"), settings)})
        mixed = "Compare DFT-D3 and nonlocal vdW; combine DFT-D3 with nonlocal vdW"
        self.assertEqual(method_conflicts(mixed, analyze_task(mixed))[0]["status"], "requires_resolution")

    def test_stage_isolation_and_traceability(self):
        task = "PBE ICHARG=11; HSE ICHARG=2"
        cut = task.index(";")
        a, b = task[:cut], task[cut + 2:]
        stages = [stage(a, id="pbe", settings={"ICHARG": 11}),
                  stage(b, id="hse", settings={"LHFCALC": True, "ICHARG": 2},
                        source_span={"start": cut + 2, "end": len(task), "text": b})]
        result = review_interpretation(task, {"stages": stages})
        self.assertEqual(result["status"], "structurally_checked")
        self.assertEqual(result["method_conflicts"], [])
        stages[1]["settings"]["ICHARG"] = 11
        self.assertIn("HYBRID_FIXED_CHARGE", {f["id"] for f in review_interpretation(task, {"stages": stages})["method_conflicts"]})

    def test_model_claim_cannot_certify_conditions_or_reuse(self):
        task = "如果声子稳定\uff0c再计算自由能"
        s = stage(task, condition="modes are stable", condition_satisfied=True)
        result = review_interpretation(task, {"stages": [s], "unresolved": []})
        self.assertEqual(result["status"], "requires_review")
        self.assertIn("CONDITION_REQUIRES_EVIDENCE", {p["code"] for p in result["pending"]})
        s.pop("condition")
        self.assertEqual(review_interpretation(task, {"stages": [s]})["status"], "requires_review")
        task = "PBE; HSE restart"
        result = review_interpretation(task, {"stages": [
            stage(task, id="pbe", objective="PBE", settings={"LHFCALC": False}),
            stage(task, id="hse", objective="HSE", settings={"LHFCALC": True}, depends_on=["pbe"], reuse_from=["pbe"]),
        ]})
        reuse = next(p for p in result["pending"] if p["code"] == "REUSE_PROVENANCE_REVIEW")
        self.assertEqual(reuse["changed_declared_tags"], ["LHFCALC"])

    def test_bad_model_interpretations_rejected(self):
        task = "HSE DOS"
        for stages in ([stage(task, source_span={"start": 0, "end": 3, "text": "HSE"})],
                       [stage(task, source_span={"start": 0, "end": len(task), "text": "invented"})],
                       [stage(task, depends_on=["missing"])], [stage(task), stage(task)],
                       [stage(task, source_span=None)], [stage(task, settings=[])],
                       [stage(task, reuse_from=["missing"])]):
            self.assertEqual(review_interpretation(task, {"stages": stages})["status"], "invalid")

    def test_explicit_exclusion_cannot_silently_become_calculation(self):
        task = "不要计算声子"
        result = review_interpretation(task, {"stages": [stage(task, objective="phonons")]})
        self.assertIn("NEGATION_INTERPRETATION_REVIEW", {p["code"] for p in result["pending"]})
        task = "不要用 ICHARG=11"
        result = review_interpretation(task, {"stages": [stage(task, settings={"ICHARG": 11})]})
        self.assertIn("FORBIDDEN_SETTING_PROPOSED", {p["code"] for p in result["pending"]})


if __name__ == "__main__":
    unittest.main()
